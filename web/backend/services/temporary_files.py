import io
import json
from pathlib import Path
from threading import RLock
from typing import Callable
from uuid import UUID, uuid4
from weakref import WeakValueDictionary

import chromadb
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from cli.utils.create_rag import embeddingFunc

MAX_FILES_PER_UPLOAD = 5
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_PDF_PAGES = 300
MAX_CHUNKS_PER_SESSION = 2000
SUPPORTED_EXTENSIONS = {".pdf", ".md", ".json"}


class TemporaryFileError(ValueError):
    pass


class TemporaryFileIndexError(RuntimeError):
    pass


class TemporaryFileManager:
    def __init__(self, embeddings_factory: Callable[[], Embeddings] = embeddingFunc):
        self._embeddings_factory = embeddings_factory
        self._stores: dict[str, tuple[chromadb.ClientAPI, Chroma, str]] = {}
        self._chunk_counts: dict[str, int] = {}
        self._registry_lock = RLock()
        # Weak values: a session's lock disappears once no caller holds it,
        # so arbitrary session IDs cannot grow this registry forever.
        self._session_locks: WeakValueDictionary[str, RLock] = WeakValueDictionary()

    def _session_lock(self, session_key: str) -> RLock:
        """Return the lock for one session so different chats don't serialize."""
        with self._registry_lock:
            lock = self._session_locks.get(session_key)
            if lock is None:
                lock = RLock()
                self._session_locks[session_key] = lock
            return lock

    def _get_or_create_store(self, session_key: str, collection_name: str) -> Chroma:
        """Create the session store under the registry lock.

        ChromaDB's in-process system registry is not safe for concurrent
        EphemeralClient creation, so that part must stay serialized even
        though the embedding work afterwards is per-session.
        """
        with self._registry_lock:
            stored = self._stores.get(session_key)
            if stored is not None:
                return stored[1]

            client = chromadb.EphemeralClient()
            vector_store = Chroma(
                client=client,
                collection_name=collection_name,
                embedding_function=self._embeddings_factory(),
            )
            self._stores[session_key] = (client, vector_store, collection_name)
            return vector_store

    @staticmethod
    def _session_key(session_id: str) -> str:
        try:
            return UUID(session_id).hex
        except (TypeError, ValueError) as exc:
            raise TemporaryFileError("A valid chat session ID is required.") from exc

    @staticmethod
    def _extract_text(filename: str, content: bytes) -> str:
        extension = Path(filename).suffix.lower()
        if extension not in SUPPORTED_EXTENSIONS:
            allowed = ", ".join(sorted(SUPPORTED_EXTENSIONS))
            raise TemporaryFileError(f"Unsupported file type. Supported formats: {allowed}.")
        if not content:
            raise TemporaryFileError(f"{filename} is empty.")

        try:
            if extension == ".pdf":
                reader = PdfReader(io.BytesIO(content))
                if len(reader.pages) > MAX_PDF_PAGES:
                    raise TemporaryFileError(
                        f"{filename} has too many pages (max {MAX_PDF_PAGES})."
                    )
                text = "\n".join(page.extract_text() or "" for page in reader.pages)
            elif extension == ".json":
                text = json.dumps(
                    json.loads(content.decode("utf-8")),
                    ensure_ascii=False,
                    indent=2,
                )
            else:
                text = content.decode("utf-8")
        except PdfReadError as exc:
            raise TemporaryFileError(f"Could not read {filename} as a PDF: {exc}") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            file_type = "JSON" if extension == ".json" else "Markdown"
            raise TemporaryFileError(f"Could not read {filename} as UTF-8 {file_type}: {exc}") from exc

        if not text.strip():
            raise TemporaryFileError(f"{filename} contains no extractable text.")
        return text

    def add_files(self, session_id: str, files: list[tuple[str, bytes]]) -> dict[str, object]:
        session_key = self._session_key(session_id)
        if not files:
            raise TemporaryFileError("Select at least one file to upload.")
        if len(files) > MAX_FILES_PER_UPLOAD:
            raise TemporaryFileError(f"You can upload at most {MAX_FILES_PER_UPLOAD} files at a time.")
        if sum(len(content) for _, content in files) > MAX_TOTAL_UPLOAD_BYTES:
            raise TemporaryFileError("The combined upload size cannot exceed 25 MB.")

        splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=120)
        documents = []
        filenames = []
        file_ids = []
        for filename, content in files:
            if len(content) > MAX_FILE_BYTES:
                raise TemporaryFileError(f"{filename} exceeds the 10 MB per-file limit.")
            safe_filename = Path(filename.replace("\\", "/")).name
            text = self._extract_text(safe_filename, content)
            file_id = uuid4().hex
            chunks = splitter.split_text(text)
            documents.extend(
                Document(
                    page_content=chunk,
                    metadata={"source": safe_filename, "file_id": file_id},
                )
                for chunk in chunks
            )
            filenames.append(safe_filename)
            file_ids.append(file_id)

        collection_name = f"omni_tmp_{session_key}"
        try:
            with self._session_lock(session_key):
                current_chunks = self._chunk_counts.get(session_key, 0)
                if current_chunks + len(documents) > MAX_CHUNKS_PER_SESSION:
                    raise TemporaryFileError(
                        "This chat's temporary file context is full "
                        f"(max {MAX_CHUNKS_PER_SESSION} chunks). Reset the chat first."
                    )
                vector_store = self._get_or_create_store(session_key, collection_name)
                vector_store.add_documents(documents)
                self._chunk_counts[session_key] = current_chunks + len(documents)
        except TemporaryFileError:
            raise
        except Exception as exc:
            raise TemporaryFileIndexError(
                "Temporary file indexing failed. Check that the configured Ollama "
                f"embedding model is available. Details: {exc}"
            ) from exc

        return {
            "files": filenames,
            "file_ids": file_ids,
            "chunks_indexed": len(documents),
        }

    def search(
        self,
        session_id: str,
        query: str,
        file_ids: list[str] | None = None,
    ) -> list[dict[str, str]]:
        session_key = self._session_key(session_id)
        if file_ids is not None and not file_ids:
            return []
        try:
            with self._session_lock(session_key):
                stored = self._stores.get(session_key)
                if stored is None:
                    return []
                search_filter = (
                    {"file_id": {"$in": file_ids}} if file_ids is not None else None
                )
                documents = stored[1].similarity_search(
                    query, k=5, filter=search_filter
                )
        except Exception as exc:
            raise TemporaryFileIndexError(
                f"Temporary file search failed. Details: {exc}"
            ) from exc

        return [
            {"source": document.metadata.get("source", "uploaded file"), "text": document.page_content}
            for document in documents
        ]

    def clear(self, session_id: str) -> bool:
        session_key = self._session_key(session_id)
        with self._session_lock(session_key):
            self._chunk_counts.pop(session_key, None)
            stored = self._stores.pop(session_key, None)
            if stored is None:
                return False
            client, _, collection_name = stored
            client.delete_collection(collection_name)
            return True

    def remove_file(self, session_id: str, file_id: str) -> bool:
        session_key = self._session_key(session_id)
        if not file_id or len(file_id) != 32:
            raise TemporaryFileError("A valid temporary file ID is required.")

        with self._session_lock(session_key):
            stored = self._stores.get(session_key)
            if stored is None:
                return False
            vector_store = stored[1]
            try:
                matching_documents = vector_store.get(where={"file_id": file_id})
                if not matching_documents["ids"]:
                    return False
                vector_store.delete(where={"file_id": file_id})
                self._chunk_counts[session_key] = max(
                    0,
                    self._chunk_counts.get(session_key, 0) - len(matching_documents["ids"]),
                )
                return True
            except Exception as exc:
                raise TemporaryFileIndexError(
                    f"Temporary file removal failed. Details: {exc}"
                ) from exc
