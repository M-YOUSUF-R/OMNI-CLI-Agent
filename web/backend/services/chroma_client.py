"""Shared persistent ChromaDB client for the web backend.

Opening a PersistentClient per request is expensive (SQLite handles, caches) and
was happening on every health poll and knowledge call. One process-wide client
is safe to share across FastAPI's threadpool workers.
"""

from pathlib import Path
from threading import Lock

import chromadb

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DB_PATH = PROJECT_ROOT / "chroma_db"

_client: chromadb.ClientAPI | None = None
_lock = Lock()


def get_chroma_client() -> chromadb.ClientAPI:
    global _client
    if _client is None:
        with _lock:
            if _client is None:
                _client = chromadb.PersistentClient(path=str(DB_PATH))
    return _client
