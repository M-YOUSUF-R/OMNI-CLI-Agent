import io
import json
from pathlib import Path
from threading import RLock
from typing import Any, Callable
from uuid import UUID, uuid4
from weakref import WeakValueDictionary

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from web.backend.services.temporary_file_stores import (
    TemporaryFileStoreError,
    resolve_store_factory,
)

MAX_FILES_PER_UPLOAD = 5
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_PDF_PAGES = 300
MAX_CHUNKS_PER_SESSION = 2000
SUPPORTED_EXTENSIONS = {".pdf", ".md", ".json"}
SEARCH_LIMIT = 5


class TemporaryFileError(ValueError):
    pass


class TemporaryFileIndexError(RuntimeError):
    pass


class TemporaryFileManager:
    """Validate and manage chat upload chunks via a selectable vector store backend.

    `TEMP_FILE_BACKEND=weaviate` (default) uses Weaviate Cloud's text2vec-weaviate;
    `TEMP_FILE_BACKEND=ollama` keeps the original local Chroma + Ollama path.
    """

    def __init__(
        self,
        backend: str | None = None,
        *,
        embeddings_factory: Callable[[], Embeddings] | None = None,
        store_factory: Callable[[], Any] | None = None,
    ):
        self._store_factory = store_factory or resolve_store_factory(
            backend, embeddings_factory
        )
        self._store = None
        self._chunk_counts: dict[str, int] = {}
        self._registry_lock = RLock()
        # Weak values: a session's lock disappears once no caller holds it,
        # so arbitrary session IDs cannot grow this registry forever.
        self._session_locks: WeakValueDictionary[str, RLock] = WeakValueDictionary()

    def _get_store(self):
        with self._registry_lock:
            if self._store is None:
                self._store = self._store_factory()
            return self._store

    def _session_lock(self, session_key: str) -> RLock:
        """Return the lock for one session so different chats don't serialize."""
        with self._registry_lock:
            lock = self._session_locks.get(session_key)
            if lock is None:
                lock = RLock()
                self._session_locks[session_key] = lock
            return lock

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
            raise TemporaryFileError(f"Could not read {filename} as UTF-8 {file_type}.") from exc

        if not text.strip():
            raise TemporaryFileError(f"{filename} contains no extractable text.")
        return text

    def add_files(self, session_id: str, files: list[tuple[str, bytes]]) -> dict[str, object]:
        session_key = self._session_key(session_id)
        if not files:
            raise TemporaryFileError("Select at least one file to upload.")
        if len(files) > MAX_FILES_PER_UPLOAD:
            raise TemporaryFileError(
                f"You can upload at most {MAX_FILES_PER_UPLOAD} files at a time."
            )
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

        try:
            with self._session_lock(session_key):
                current_chunks = self._chunk_counts.get(session_key, 0)
                if current_chunks + len(documents) > MAX_CHUNKS_PER_SESSION:
                    raise TemporaryFileError(
                        "This chat's temporary file context is full "
                        f"(max {MAX_CHUNKS_PER_SESSION} chunks). Reset the chat first."
                    )
                try:
                    self._get_store().add_chunks(session_key, documents, file_ids)
                except TemporaryFileStoreError as exc:
                    raise TemporaryFileIndexError(str(exc)) from exc
                self._chunk_counts[session_key] = current_chunks + len(documents)
        except (TemporaryFileError, TemporaryFileIndexError):
            raise
        except Exception as exc:
            raise TemporaryFileIndexError(
                "Temporary file indexing failed. Details: "
                f"{exc}"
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
                return self._get_store().search_chunks(
                    session_key, query, SEARCH_LIMIT, file_ids
                )
        except TemporaryFileStoreError as exc:
            raise TemporaryFileIndexError(str(exc)) from exc
        except Exception as exc:
            raise TemporaryFileIndexError(
                f"Temporary file search failed. Details: {exc}"
            ) from exc

    def clear(self, session_id: str) -> bool:
        session_key = self._session_key(session_id)
        with self._session_lock(session_key):
            self._get_store().clear_session(session_key)
            return self._chunk_counts.pop(session_key, None) is not None

    def remove_file(self, session_id: str, file_id: str) -> bool:
        if not file_id or len(file_id) != 32:
            raise TemporaryFileError("A valid temporary file ID is required.")

        session_key = self._session_key(session_id)
        with self._session_lock(session_key):
            try:
                deleted = self._get_store().delete_file(session_key, file_id)
            except TemporaryFileStoreError as exc:
                raise TemporaryFileIndexError(str(exc)) from exc
            except Exception as exc:
                raise TemporaryFileIndexError(
                    f"Temporary file removal failed. Details: {exc}"
                ) from exc
            if not deleted:
                return False
            self._chunk_counts[session_key] = max(
                0, self._chunk_counts.get(session_key, 0) - deleted
            )
            return True
