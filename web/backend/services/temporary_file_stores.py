"""Storage backends for TemporaryFileManager.

- WeaviateStore (default): Weaviate Cloud with server-side text2vec-weaviate embeddings.
- OllamaChromaStore: original local Chroma EphemeralClient + OllamaEmbeddings.
"""

import time
from threading import RLock
from typing import Any, Callable

import chromadb
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from weaviate.classes.config import Configure, DataType, Property
from weaviate.classes.query import Filter

from cli.utils.create_rag import embeddingFunc, weaviateClient

TEMP_COLLECTION = "TemporaryFileChunk"


class TemporaryFileStoreError(RuntimeError):
    pass


def _waitForIndexing(collection, session_key: str, file_id: str):
    """Wait briefly for Weaviate's inverted index before the next query."""
    where = (
        Filter.by_property("session_key").equal(session_key)
        & Filter.by_property("file_id").equal(file_id)
    )
    for _ in range(20):
        if collection.query.fetch_objects(limit=1, filters=where).objects:
            return
        time.sleep(0.1)


class WeaviateStore:
    """Shared Weaviate collection for temporary upload chunks."""

    def __init__(self):
        self._registry_lock = RLock()
        self._collection = None

    def _get_collection(self):
        with self._registry_lock:
            if self._collection is None:
                client = weaviateClient()
                if not client.collections.exists(TEMP_COLLECTION):
                    client.collections.create(
                        name=TEMP_COLLECTION,
                        vector_config=Configure.Vectors.text2vec_weaviate(
                            source_properties=["content"]
                        ),
                        properties=[
                            Property(name="content", data_type=DataType.TEXT),
                            Property(name="source", data_type=DataType.TEXT),
                            Property(name="file_id", data_type=DataType.TEXT),
                            Property(name="session_key", data_type=DataType.TEXT),
                        ],
                    )
                self._collection = client.collections.get(TEMP_COLLECTION)
            return self._collection

    def add_chunks(self, session_key: str, documents: list[Document], file_ids: list[str]):
        collection = self._get_collection()
        try:
            with collection.batch.dynamic() as batch:
                for doc in documents:
                    batch.add_object(
                        properties={
                            "content": doc.page_content,
                            "source": doc.metadata["source"],
                            "file_id": doc.metadata["file_id"],
                            "session_key": session_key,
                        }
                    )
            failed = collection.batch.failed_objects
            if failed:
                raise TemporaryFileStoreError(
                    "Temporary file indexing failed in Weaviate: "
                    f"{len(failed)} chunk(s) were rejected."
                )
            _waitForIndexing(collection, session_key, file_ids[0])
        except TemporaryFileStoreError:
            raise
        except Exception as exc:
            raise TemporaryFileStoreError(
                "Temporary file indexing failed. Check that WEAVIATE_URL and "
                f"WEAVIATE_API_KEY are configured. Details: {exc}"
            ) from exc

    def search_chunks(
        self,
        session_key: str,
        query: str,
        limit: int,
        file_ids: list[str] | None = None,
    ) -> list[dict[str, str]]:
        collection = self._get_collection()
        where = Filter.by_property("session_key").equal(session_key)
        if file_ids is not None:
            where = where & Filter.by_property("file_id").contains_any(file_ids)
        response = collection.query.near_text(query=query, limit=limit, filters=where)
        return [
            {
                "source": doc.properties.get("source", "uploaded file"),
                "text": doc.properties.get("content", ""),
            }
            for doc in response.objects
        ]

    def delete_file(self, session_key: str, file_id: str) -> int:
        collection = self._get_collection()
        result = collection.data.delete_many(
            where=(
                Filter.by_property("session_key").equal(session_key)
                & Filter.by_property("file_id").equal(file_id)
            )
        )
        return getattr(result, "successful", 0)

    def clear_session(self, session_key: str):
        collection = self._get_collection()
        collection.data.delete_many(
            where=Filter.by_property("session_key").equal(session_key)
        )


class OllamaChromaStore:
    """Original per-session Chroma store using local Ollama embeddings."""

    def __init__(self, embeddings_factory: Callable[[], Embeddings] = embeddingFunc):
        self._embeddings_factory = embeddings_factory
        self._stores: dict[str, tuple[chromadb.ClientAPI, Chroma, str]] = {}
        self._registry_lock = RLock()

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

    def add_chunks(self, session_key: str, documents: list[Document], file_ids: list[str]):
        try:
            collection_name = f"omni_tmp_{session_key}"
            vector_store = self._get_or_create_store(session_key, collection_name)
            vector_store.add_documents(documents)
        except Exception as exc:
            raise TemporaryFileStoreError(
                "Temporary file indexing failed. Check that the configured Ollama "
                f"embedding model is available. Details: {exc}"
            ) from exc

    def search_chunks(
        self,
        session_key: str,
        query: str,
        limit: int,
        file_ids: list[str] | None = None,
    ) -> list[dict[str, str]]:
        try:
            stored = self._stores.get(session_key)
            if stored is None:
                return []
            search_filter = {"file_id": {"$in": file_ids}} if file_ids is not None else None
            documents = stored[1].similarity_search(
                query, k=limit, filter=search_filter
            )
        except Exception as exc:
            raise TemporaryFileStoreError(
                f"Temporary file search failed. Details: {exc}"
            ) from exc
        return [
            {
                "source": doc.metadata.get("source", "uploaded file"),
                "text": doc.page_content,
            }
            for doc in documents
        ]

    def delete_file(self, session_key: str, file_id: str) -> int:
        try:
            stored = self._stores.get(session_key)
            if stored is None:
                return 0
            vector_store = stored[1]
            matching_documents = vector_store.get(where={"file_id": file_id})
            if not matching_documents["ids"]:
                return 0
            vector_store.delete(where={"file_id": file_id})
            return len(matching_documents["ids"])
        except Exception as exc:
            raise TemporaryFileStoreError(
                f"Temporary file removal failed. Details: {exc}"
            ) from exc

    def clear_session(self, session_key: str):
        stored = self._stores.pop(session_key, None)
        if stored is not None:
            client, _, collection_name = stored
            client.delete_collection(collection_name)


def resolve_store_factory(
    backend: str | None = None,
    embeddings_factory: Callable[[], Embeddings] | None = None,
) -> Callable[[], Any]:
    """Select the temporary-file storage backend.

    `TEMP_FILE_BACKEND=ollama` (or passing `embeddings_factory`) keeps the original
    local Ollama + Chroma behavior; `weaviate` is the default.
    """
    if embeddings_factory is not None:
        return lambda: OllamaChromaStore(embeddings_factory=embeddings_factory)
    import os

    mode = (backend or os.getenv("TEMP_FILE_BACKEND", "weaviate")).strip().lower()
    if mode in ("weaviate", "cloud"):
        return WeaviateStore
    if mode in ("ollama", "chroma", "local"):
        return OllamaChromaStore
    raise ValueError(
        f"Unknown TEMP_FILE_BACKEND '{mode}'. Use 'weaviate' or 'ollama'."
    )
