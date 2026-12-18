from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
import asyncio
import os
from pathlib import Path
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
from web.backend.services.chroma_client import get_chroma_client

router = APIRouter(prefix="/api/knowledge", tags=["Knowledge Base & RAG"])

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_PDF_PAGES = 300
MAX_CHUNKS_PER_UPLOAD = 2000
MAX_COLLECTION_DOCUMENTS = 50_000
ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md", ".json"}

class SearchQueryRequest(BaseModel):
    query: str
    collection_name: str
    limit: Optional[int] = 4

class AddKnowledgeRequest(BaseModel):
    collection_name: str
    text_content: str

@router.get("/collections", summary="List all ChromaDB collections")
def list_collections() -> List[Dict[str, Any]]:
    try:
        client = get_chroma_client()
        collections = client.list_collections()
        res = []
        for c in collections:
            count = c.count()
            res.append({
                "name": c.name,
                "count": count,
                "metadata": c.metadata or {}
            })
        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/search", summary="Search documents in vector database")
def search_knowledge(req: SearchQueryRequest):
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")
    try:
        client = get_chroma_client()
        collection = client.get_collection(name=req.collection_name)
        limit = max(1, min(req.limit or 4, collection.count() or 1))

        # Query collection directly
        results = collection.query(
            query_texts=[req.query],
            n_results=limit
        )
        
        documents = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0] if results.get("distances") else []

        formatted = []
        for i, doc in enumerate(documents):
            meta = (metadatas[i] if i < len(metadatas) else None) or {}
            dist = distances[i] if i < len(distances) else None
            formatted.append({
                "content": doc,
                "metadata": meta,
                "score": round(1.0 - (dist or 0.0), 3) if dist is not None else 1.0
            })

        return {
            "query": req.query,
            "collection": req.collection_name,
            "results": formatted
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Search failed: {str(e)}")

def _ingest_document(filename: str, content_bytes: bytes, collection_name: str) -> int:
    """Parse, split, embed and store a document (runs in a worker thread)."""
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type. Supported formats: {allowed}.",
        )

    if suffix == ".pdf":
        import io

        reader = PdfReader(io.BytesIO(content_bytes))
        if len(reader.pages) > MAX_PDF_PAGES:
            raise HTTPException(
                status_code=413,
                detail=f"PDF has too many pages (max {MAX_PDF_PAGES}).",
            )
        extracted_text = "\n".join(page.extract_text() or "" for page in reader.pages)
    else:
        extracted_text = content_bytes.decode("utf-8", errors="ignore")

    if not extracted_text.strip():
        raise HTTPException(status_code=400, detail="Uploaded file contained no parseable text")

    text_splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
    chunks = text_splitter.split_text(extracted_text)
    if len(chunks) > MAX_CHUNKS_PER_UPLOAD:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Document is too large: {len(chunks)} chunks "
                f"(max {MAX_CHUNKS_PER_UPLOAD})."
            ),
        )

    client = get_chroma_client()
    collection = client.get_or_create_collection(name=collection_name)
    if collection.count() + len(chunks) > MAX_COLLECTION_DOCUMENTS:
        raise HTTPException(
            status_code=413,
            detail=f"Collection '{collection_name}' is full (max {MAX_COLLECTION_DOCUMENTS} chunks).",
        )

    ids = [f"{collection_name}_{i}_{os.urandom(3).hex()}" for i in range(len(chunks))]
    metas = [{"source": filename, "chunk_index": i} for i in range(len(chunks))]

    collection.add(documents=chunks, ids=ids, metadatas=metas)
    return len(chunks)


@router.post("/upload", summary="Upload and ingest a document into ChromaDB")
async def upload_document(
    collection_name: str = Form(...),
    file: UploadFile = File(...)
):
    safe_collection_name = collection_name.strip().replace(" ", "_")
    if not safe_collection_name:
        raise HTTPException(status_code=400, detail="A collection name is required")

    try:
        filename = file.filename or "upload"

        # Read file contents (bounded to protect the server from oversized uploads)
        content_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(content_bytes) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"File is too large. Maximum upload size is {MAX_UPLOAD_BYTES // (1024 * 1024)} MB",
            )

        # PDF parsing and embedding are CPU-bound; keep the event loop free.
        chunks_ingested = await asyncio.to_thread(
            _ingest_document, filename, content_bytes, safe_collection_name
        )

        return {
            "status": "success",
            "collection": safe_collection_name,
            "file": filename,
            "chunks_ingested": chunks_ingested
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/collections/{collection_name}", summary="Delete a ChromaDB collection")
def delete_collection(collection_name: str):
    try:
        client = get_chroma_client()
        client.delete_collection(name=collection_name)
        return {"status": "deleted", "collection": collection_name}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
