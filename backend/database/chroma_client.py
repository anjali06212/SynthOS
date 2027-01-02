import logging
from functools import lru_cache
from typing import Any

try:
    from chromadb import PersistentClient
    from chromadb.api import ClientAPI
    from chromadb.config import Settings as ChromaSettings
    from chromadb.errors import NotFoundError

    _CHROMADB_AVAILABLE = True
except ImportError:
    PersistentClient = None  # type: ignore[assignment,misc]
    ClientAPI = Any  # type: ignore[assignment,misc]
    ChromaSettings = None  # type: ignore[assignment,misc]
    NotFoundError = Exception  # type: ignore[assignment,misc]
    _CHROMADB_AVAILABLE = False

from config.settings import get_settings
from services.bm25 import bm25_sparse_vectors, sparse_vector_to_metadata

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_chroma() -> ClientAPI | None:
    """Return a cached ChromaDB persistent client, or None if chromadb is not installed."""
    if not _CHROMADB_AVAILABLE or PersistentClient is None or ChromaSettings is None:
        logger.info("chromadb is not installed; Chroma client disabled.")
        return None

    settings = get_settings()
    return PersistentClient(
        path=settings.chroma_persist_dir,
        settings=ChromaSettings(anonymized_telemetry=False),
    )


def create_chroma_collection(collection_id: str, metadata: dict | None = None) -> None:
    """
    Create a ChromaDB collection keyed by the Supabase collection UUID.
    Called immediately after the Supabase row is inserted.
    """
    client = get_chroma()
    if client is None:
        return

    client.get_or_create_collection(
        name=collection_id,
        metadata=metadata or {},
    )


def delete_chroma_collection(collection_id: str) -> None:
    """
    Delete the ChromaDB collection.
    Safe to call even if it doesn't exist: a NotFoundError (already deleted) is expected
    and ignored. Any other failure (outage, permission error, disk issue) is logged rather
    than silently swallowed.
    Called immediately before or after the Supabase row is deleted.
    """
    client = get_chroma()
    if client is None:
        return

    try:
        client.delete_collection(name=collection_id)
    except NotFoundError:
        pass
    except Exception as exc:
        logger.warning("Failed to delete Chroma collection %s: %s", collection_id, exc)


def get_chroma_collection(collection_id: str) -> Any | None:
    """Return the ChromaDB collection object for querying / adding documents, or None if unavailable."""
    client = get_chroma()
    if client is None:
        return None

    return client.get_collection(name=collection_id)


def add_item_chunks(
    collection_id: str,
    item_id: str,
    chunks: list[str],
    embeddings: list[list[float]],
    source_name: str,
) -> None:
    collection = get_chroma_collection(collection_id)
    if collection is None:
        return

    sparse_vectors = bm25_sparse_vectors(chunks)
    collection.add(
        ids=[f"{item_id}_{i}" for i in range(len(chunks))],
        documents=chunks,
        embeddings=embeddings,
        metadatas=[
            {
                "item_id": item_id,
                "collection_id": collection_id,
                "source_name": source_name,
                "chunk_index": i,
                **sparse_vector_to_metadata(sparse_vectors[i]),
            }
            for i in range(len(chunks))
        ],
    )


def delete_item_chunks(collection_id: str, item_id: str) -> None:
    """Delete all chunks belonging to one item from its parent Chroma collection."""
    try:
        collection = get_chroma_collection(collection_id)
        if collection is None:
            return
        collection.delete(where={"item_id": item_id})
    except Exception as exc:
        logger.error(
            "Failed to delete chunks for item %s in collection %s: %s",
            item_id,
            collection_id,
            exc,
        )
