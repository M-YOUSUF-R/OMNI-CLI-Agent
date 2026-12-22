import asyncio
from fastapi import APIRouter, HTTPException, Header, UploadFile, File, Form
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel
from typing import Optional, List, Dict, Any, Literal
from uuid import UUID
from web.backend.services.agent_service import agent_manager
from web.backend.services.chat_pdf import messages_to_markdown, render_markdown_pdf
from web.backend.services.temporary_files import (
    MAX_FILES_PER_UPLOAD,
    MAX_FILE_BYTES,
    MAX_TOTAL_UPLOAD_BYTES,
    TemporaryFileError,
    TemporaryFileIndexError,
)

router = APIRouter(prefix="/api/chat", tags=["Agent Chat & REPL"])

MAX_PDF_MARKDOWN_CHARS = 2_000_000

class ChatRequest(BaseModel):
    query: str
    thread_id: Optional[str] = "web-agent-session"
    model_id: Optional[str] = None
    custom_api_key: Optional[str] = None
    mode: Literal["basic", "agent"] = "agent"
    permission_mode: Literal["strict", "safe", "auto"] = "safe"
    session_id: Optional[str] = None
    file_ids: Optional[List[str]] = None

class ClearTemporaryFilesRequest(BaseModel):
    session_id: str

class RemoveTemporaryFileRequest(BaseModel):
    session_id: str
    file_id: str

class ToolDecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]

class ExportMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    timestamp: Optional[str] = None
    model: Optional[str] = None
    resolvedModel: Optional[str] = None

class ChatPdfExportRequest(BaseModel):
    markdown: Optional[str] = None
    messages: Optional[List[ExportMessage]] = None

class ImportMemoryRequest(BaseModel):
    session_id: str
    messages: List[ExportMessage]

class ClearMemoryRequest(BaseModel):
    session_id: str


def _validate_session_id(session_id: str) -> str:
    try:
        return str(UUID(session_id))
    except (TypeError, ValueError, AttributeError) as exc:
        raise HTTPException(
            status_code=400, detail="A valid chat session ID is required."
        ) from exc


def _clear_memory(session_id: str) -> Dict[str, Any]:
    session_id = _validate_session_id(session_id)
    agent_manager.clear_thread_memory(session_id)
    return {"status": "cleared", "session_id": session_id}

@router.post("/stream", summary="Stream agent responses with token SSE and tool permission gating")
async def chat_stream(
    req: ChatRequest,
    x_openrouter_key: Optional[str] = Header(None, alias="X-OpenRouter-Key"),
    x_gemini_key: Optional[str] = Header(None, alias="X-Gemini-Key"),
    x_freeai_key: Optional[str] = Header(None, alias="X-FreeAI-Key")
):
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    # Canonical form so memory set/clear always target the same thread.
    session_id = _validate_session_id(req.session_id) if req.session_id else None

    # Resolve custom API key
    resolved_key = req.custom_api_key
    if not resolved_key:
        effective_model = req.model_id or agent_manager.current_model_id
        if "gemini" in effective_model:
            resolved_key = x_gemini_key
        elif "freeai" in effective_model or "coding:free" in effective_model:
            resolved_key = x_freeai_key
        else:
            resolved_key = x_openrouter_key

    return StreamingResponse(
        agent_manager.stream_query(
            query=req.query,
            thread_id=req.thread_id,
            model_id=req.model_id,
            custom_api_key=resolved_key,
            permission_mode=req.permission_mode,
            session_id=session_id,
            file_ids=req.file_ids,
            mode=req.mode,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

@router.post("/files", summary="Temporarily index files for this chat")
async def upload_chat_files(
    session_id: str = Form(...),
    files: List[UploadFile] = File(...),
):
    if not files or len(files) > MAX_FILES_PER_UPLOAD:
        raise HTTPException(
            status_code=400,
            detail=f"Select between 1 and {MAX_FILES_PER_UPLOAD} files.",
        )

    uploaded_files = []
    total_bytes = 0
    try:
        for file in files:
            filename = file.filename or ""
            content = await file.read(MAX_FILE_BYTES + 1)
            total_bytes += len(content)
            if total_bytes > MAX_TOTAL_UPLOAD_BYTES:
                raise HTTPException(
                    status_code=400,
                    detail="The combined upload size cannot exceed 25 MB.",
                )
            uploaded_files.append((filename, content))
    finally:
        await asyncio.gather(*(file.close() for file in files))

    try:
        return await asyncio.to_thread(
            agent_manager.temporary_files.add_files, session_id, uploaded_files
        )
    except TemporaryFileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TemporaryFileIndexError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

@router.post("/files/remove", summary="Remove one temporary file from this chat")
async def remove_chat_file(req: RemoveTemporaryFileRequest):
    try:
        removed = await asyncio.to_thread(
            agent_manager.temporary_files.remove_file,
            req.session_id,
            req.file_id,
        )
    except TemporaryFileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TemporaryFileIndexError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not removed:
        raise HTTPException(status_code=404, detail="Temporary file not found.")
    return {"status": "removed", "file_id": req.file_id}

@router.post("/files/clear", summary="Clear temporary files for this chat")
def clear_chat_files(req: ClearTemporaryFilesRequest):
    try:
        cleared = agent_manager.temporary_files.clear(req.session_id)
    except TemporaryFileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "cleared" if cleared else "already_clear"}

@router.post("/memory/import", summary="Import saved chat memory into a session")
async def import_chat_memory(req: ImportMemoryRequest):
    session_id = _validate_session_id(req.session_id)
    try:
        imported = await asyncio.to_thread(
            agent_manager.import_thread_memory,
            session_id,
            [message.model_dump() for message in req.messages],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Memory import failed: {exc}"
        ) from exc

    return {
        "status": "imported",
        "session_id": session_id,
        "messages_imported": imported,
    }


@router.post("/memory/clear", summary="Clear in-memory chat state (beacon-friendly)")
def clear_chat_memory(req: ClearMemoryRequest):
    return _clear_memory(req.session_id)


@router.delete("/memory/{session_id}", summary="Delete in-memory chat state")
def delete_chat_memory(session_id: str):
    return _clear_memory(session_id)


@router.post("/tool-gates/{gate_id}/decision", summary="Approve or reject a paused tool call")
async def decide_tool_call(gate_id: str, req: ToolDecisionRequest):
    try:
        agent_manager.decide_tool(gate_id, req.decision)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "accepted", "gate_id": gate_id, "decision": req.decision}

@router.post("/export/pdf", summary="Download selected chat messages as a PDF")
def export_chat_pdf(req: ChatPdfExportRequest):
    # The UI already knows how to serialize a chat to Markdown; reuse that text
    # so the PDF and the .md export always match.
    markdown_text = (req.markdown or "").strip()
    if not markdown_text and req.messages:
        markdown_text = messages_to_markdown(req.messages).strip()
    if not markdown_text:
        raise HTTPException(
            status_code=400,
            detail="At least one message or markdown content is required",
        )
    if len(markdown_text) > MAX_PDF_MARKDOWN_CHARS:
        raise HTTPException(
            status_code=413,
            detail="Chat is too large to export as PDF. Export as Markdown or JSON instead.",
        )

    try:
        pdf = render_markdown_pdf(markdown_text)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"PDF export failed: {exc}") from exc

    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="omni-chat.pdf"'},
    )

@router.get("/history", summary="Get recent chat interactions")
def get_history() -> List[Dict[str, Any]]:
    return agent_manager.history

@router.post("/clear", summary="Clear chat interaction history")
def clear_history():
    agent_manager.history.clear()
    return {"status": "cleared"}
