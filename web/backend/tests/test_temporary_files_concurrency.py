"""Concurrency regression test for TemporaryFileManager (no network needed).

Run from the project root:
    .venv\\Scripts\\python.exe web/backend/tests/test_temporary_files_concurrency.py
"""

import gc
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from langchain_core.embeddings import Embeddings  # noqa: E402

from web.backend.services.temporary_files import TemporaryFileManager  # noqa: E402


class FakeEmbeddings(Embeddings):
    """Deterministic local embeddings so the test never calls Ollama."""

    def embed_documents(self, texts):
        return [[1.0, 0.0, 0.0] for _ in texts]

    def embed_query(self, text):
        return [1.0, 0.0, 0.0]


def main() -> None:
    manager = TemporaryFileManager(embeddings_factory=FakeEmbeddings)
    sessions = [
        "11111111-1111-1111-1111-111111111111",
        "22222222-2222-2222-2222-222222222222",
        "33333333-3333-3333-3333-333333333333",
        "44444444-4444-4444-4444-444444444444",
    ]

    def work(session: str):
        result = manager.add_files(session, [("note.md", f"hello {session}".encode())])
        hits = manager.search(session, "hello")
        removed = manager.remove_file(session, result["file_ids"][0])
        cleared = manager.clear(session)
        return result["chunks_indexed"], len(hits), removed, cleared

    # Different sessions must run concurrently without racing on Chroma setup.
    with ThreadPoolExecutor(max_workers=len(sessions)) as pool:
        results = list(pool.map(work, sessions))
    assert all(chunks >= 1 and hits >= 1 and removed and cleared
               for chunks, hits, removed, cleared in results), results

    # Two threads on the SAME session must serialize safely.
    shared_session = "55555555-5555-5555-5555-555555555555"

    def add_shared(label: str):
        return manager.add_files(shared_session, [(f"{label}.md", label.encode())])

    with ThreadPoolExecutor(max_workers=2) as pool:
        shared_results = list(pool.map(add_shared, ["alpha", "beta"]))
    assert all(result["chunks_indexed"] >= 1 for result in shared_results)
    assert len(manager.search(shared_session, "alpha")) >= 1
    assert manager.clear(shared_session)

    # Idle per-session locks must not accumulate forever.
    gc.collect()
    assert len(manager._session_locks) == 0, dict(manager._session_locks)

    print("temporary file manager concurrency OK")


if __name__ == "__main__":
    main()
