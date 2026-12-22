import atexit
import os
import re
from functools import lru_cache

import weaviate
from weaviate.classes.config import Configure, DataType, Property
from weaviate.classes.init import Auth

from langchain_core.documents import Document
from langchain_core.tools import tool
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from rich.console import Console

from dotenv import load_dotenv
load_dotenv()

from .open_pdf import readPdf

console = Console()

COLLECTION_PREFIX = "KnowledgeBase_"
_weaviate_client = None


@lru_cache(maxsize=1)
def embeddingFunc():
  # Local Ollama embeddings for the optional Chroma/Ollama temporary-file backend.
  return OllamaEmbeddings(model="nomic-embed-text:latest")


@lru_cache(maxsize=1)
def weaviateClient():
  """Connect to Weaviate Cloud using WEAVIATE_URL and WEAVIATE_API_KEY."""
  global _weaviate_client
  weaviate_url = os.environ.get("WEAVIATE_URL")
  weaviate_api_key = os.environ.get("WEAVIATE_API_KEY")
  if not weaviate_url or not weaviate_api_key:
    raise RuntimeError(
      "Weaviate is not configured. Set WEAVIATE_URL and WEAVIATE_API_KEY in .env."
    )
  _weaviate_client = weaviate.connect_to_weaviate_cloud(
    cluster_url=weaviate_url,
    auth_credentials=Auth.api_key(weaviate_api_key),
  )
  return _weaviate_client


@atexit.register
def _closeWeaviateClient():
  global _weaviate_client
  if _weaviate_client is not None:
    _weaviate_client.close()
    _weaviate_client = None


def _weaviateCollectionName(collection_name: str) -> str:
  """Normalize a user-facing name into a valid Weaviate collection name."""
  safe_name = re.sub(r"[^0-9A-Za-z_]", "_", (collection_name or "").strip())
  if not safe_name:
    raise ValueError("collection_name must not be empty")
  return f"{COLLECTION_PREFIX}{safe_name}"


def _getOrCreateCollection(client, collection_name: str):
  name = _weaviateCollectionName(collection_name)
  if not client.collections.exists(name):
    client.collections.create(
      name=name,
      vector_config=Configure.Vectors.text2vec_weaviate(),
      properties=[
        Property(name="content", data_type=DataType.TEXT),
        Property(name="source", data_type=DataType.TEXT),
      ],
    )
  return client.collections.get(name)


def _addChunks(collection_name: str, documents: list[Document]):
  client = weaviateClient()
  collection = _getOrCreateCollection(client, collection_name)
  with collection.batch.dynamic() as batch:
    for doc in documents:
      batch.add_object(
        properties={
          "content": doc.page_content,
          "source": doc.metadata.get("source", ""),
        }
      )
  failed = collection.batch.failed_objects
  if failed:
    raise RuntimeError(
      f"Failed to index {len(failed)} chunk(s) into Weaviate collection '{collection_name}'."
    )
  console.print("[bold green]+ Knowledge Base Updated.[/bold green]\n")


def createKnowledgeBaseFromExternalResource():
  text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=500,
    chunk_overlap=50
  )

  doc_name, pdf = readPdf()
  if pdf is None:
    console.print('[red]x Nothing entered in knowledgebase...[/red]')
    return
  chunks = text_splitter.split_documents(pdf)
  print("creating vector database...")
  try:
    _addChunks(doc_name, chunks)
  except Exception as exc:
    console.print(f'[red]x Failed to update knowledge base: {exc}[/red]')


@tool
def createKnowledgeBaseByAI(collection_name: str, information: str):
  """Add information in the knowledgebase
  Args:
    collection_name:str -> the knowledge collection name to search the require information form knowlebase.
    information:str -> the information which will be saved in knowledgebase.
  """
  text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=500,
    chunk_overlap=50
  )
  raw_docuemnt = Document(page_content=information)

  docs = text_splitter.split_documents([raw_docuemnt])
  _addChunks(collection_name, docs)


@tool
def deleteKnowledgeByCollection(collection_name: str):
  """Can Delete a specific collection_name's datas from knowledgebase
  Args:
    collection_name:str-> name of the collection
  """
  client = weaviateClient()
  name = _weaviateCollectionName(collection_name)
  if client.collections.exists(name):
    client.collections.delete(name)


@tool
def deleteKnowledgeAllCollection():
  """Can Delete entire knowledgebase stored in Weaviate.
  """
  client = weaviateClient()
  for name in client.collections.list_all():
    if name.startswith(COLLECTION_PREFIX):
      client.collections.delete(name)


@tool
def listChromaCollectionName() -> list[str]:
  """List all knowledge base collection names to search them in `searchKnowledgeBase` function
  return:
    collections:list[str] -> all the collection name
  """
  client = weaviateClient()
  return [
    name[len(COLLECTION_PREFIX):]
    for name in client.collections.list_all()
    if name.startswith(COLLECTION_PREFIX)
  ]


@tool
def searchKnowledgeBase(query: str, collection_name: str) -> str:
  """Search the Weaviate knowledge base.
  Args:
    query:str -> the query to search from the knowledgebase
    collection_name:str -> the collection of related content which was used to create the knowledgebase
  """
  client = weaviateClient()
  name = _weaviateCollectionName(collection_name)
  if not client.collections.exists(name):
    return ""
  collection = client.collections.get(name)
  response = collection.query.near_text(query=query, limit=2)
  return "\n\n".join(str(obj.properties.get("content", "")) for obj in response.objects)


if __name__ == "__main__":
  print(weaviateClient().is_ready())
