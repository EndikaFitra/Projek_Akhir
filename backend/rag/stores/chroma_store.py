"""ChromaDB dense store (docs/RAG_PIPELINE.md § 4, docs/DATABASE_SCHEMA.md § 2).

One collection per chunking method (``chunks_{method}``) with cosine HNSW. Chunk ids are
the deterministic `Chunk.chunk_id`, so re-indexing the same corpus is an idempotent upsert;
`delete_stale` removes vectors that are no longer part of the current chunk set.

Only primitive metadata values are stored (Chroma requirement): lists are joined with
``" > "`` and ``None`` values are omitted.
"""

from collections.abc import Collection as IterableCollection
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, cast

import chromadb
from chromadb.api import ClientAPI
from chromadb.api.models.Collection import Collection
from chromadb.api.types import Where

from rag.chunking.base import Chunk
from rag.config import RAGConfig

COLLECTION_PREFIX = "chunks_"
_METADATA_KEYS = (
    "title",
    "category",
    "year",
    "source_url",
    "heading_path",
    "bab",
    "pasal",
    "ayat",
    "n_tokens",
)


def collection_name(method: str) -> str:
    """Chroma collection for a chunking method (``chunks_recursive``...)."""
    return f"{COLLECTION_PREFIX}{method}"


def to_chroma_metadata(chunk: Chunk) -> dict[str, str | int | float | bool]:
    """Primitive-only metadata for one vector (RAG_PIPELINE § 4).

    Args:
        chunk: Chunk to convert.

    Returns:
        ``doc_id``, ``method``, ``index``, ``is_active`` plus the chunk metadata keys
        that are not ``None`` (``heading_path`` joined with ``" > "``).
    """
    out: dict[str, str | int | float | bool] = {
        "doc_id": chunk.doc_id,
        "method": chunk.method,
        "index": int(chunk.index),
        "is_active": True,
    }
    for key in _METADATA_KEYS:
        value: Any = chunk.metadata.get(key)
        if value is None:
            continue
        if key == "heading_path":
            path: Sequence[str] = value
            out[key] = " > ".join(path)
        elif isinstance(value, bool | int | float | str):
            out[key] = value
    return out


@dataclass(frozen=True)
class Hit:
    """One dense query result (cosine distance: 0 = identical)."""

    chunk_id: str
    text: str
    metadata: dict[str, Any]
    distance: float


class ChromaStore:
    """Thin wrapper around one Chroma collection.

    Args:
        method: Chunking method (collection ``chunks_{method}``).
        client: Chroma client (HTTP in production, persistent/ephemeral in tests).
    """

    def __init__(self, method: str, client: ClientAPI) -> None:
        self.method = method
        self.client = client
        self.collection: Collection = client.get_or_create_collection(
            name=collection_name(method),
            metadata={"hnsw:space": "cosine"},
            embedding_function=None,
        )

    @classmethod
    def http(cls, method: str, config: RAGConfig | None = None) -> "ChromaStore":
        """Store backed by the Chroma server from `RAGConfig` (``CHROMA_HOST/PORT``)."""
        cfg = config or RAGConfig()
        client = chromadb.HttpClient(host=cfg.chroma_host, port=cfg.chroma_port)
        return cls(method, client)

    def count(self) -> int:
        """Number of vectors in the collection."""
        return int(self.collection.count())

    def ids(self) -> list[str]:
        """All chunk ids currently stored."""
        result = self.collection.get(include=[])
        return [str(i) for i in result["ids"]]

    def upsert(
        self,
        chunks: Sequence[Chunk],
        embeddings: Sequence[Sequence[float]],
        batch_size: int = 256,
    ) -> int:
        """Upsert ``chunks`` with their vectors in batches.

        Args:
            chunks: Chunks to store.
            embeddings: One vector per chunk, same order.
            batch_size: Upsert batch size.

        Returns:
            Number of chunks written.

        Raises:
            ValueError: If the lengths of ``chunks`` and ``embeddings`` differ.
        """
        if len(chunks) != len(embeddings):
            raise ValueError(
                f"chunks ({len(chunks)}) dan embeddings ({len(embeddings)}) tidak sama panjang"
            )
        if not chunks:
            return 0
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start : start + batch_size]
            self.collection.upsert(
                ids=[c.chunk_id for c in batch],
                embeddings=cast(Any, [list(v) for v in embeddings[start : start + batch_size]]),
                documents=[c.text for c in batch],
                metadatas=[to_chroma_metadata(c) for c in batch],
            )
        return len(chunks)

    def delete_ids(self, ids: Iterable[str]) -> int:
        """Delete vectors by chunk id; returns the number requested."""
        wanted = list(ids)
        for start in range(0, len(wanted), 1000):
            self.collection.delete(ids=wanted[start : start + 1000])
        return len(wanted)

    def delete_by_doc(self, doc_ids: Iterable[str]) -> int:
        """Delete every vector of the given documents; returns the number of documents."""
        wanted = list(doc_ids)
        if wanted:
            self.collection.delete(where=cast(Any, {"doc_id": {"$in": wanted}}))
        return len(wanted)

    def ids_for_document(self, doc_id: str) -> list[str]:
        """Chunk ids stored for one document."""
        result = self.collection.get(where=cast(Any, {"doc_id": doc_id}), include=[])
        return [str(i) for i in result["ids"]]

    def set_document_active(self, doc_id: str, is_active: bool) -> int:
        """Flip the ``is_active`` metadata flag of every vector of ``doc_id``.

        Retrieval queries filter on ``is_active`` so deactivated documents disappear from
        dense results without re-embedding.

        Returns:
            Number of vectors updated.
        """
        ids = self.ids_for_document(doc_id)
        for start in range(0, len(ids), 1000):
            batch = ids[start : start + 1000]
            self.collection.update(
                ids=batch,
                metadatas=cast(Any, [{"is_active": is_active} for _ in batch]),
            )
        return len(ids)

    def delete_stale(self, keep_ids: IterableCollection[str]) -> int:
        """Delete vectors whose id is not in ``keep_ids`` (rebuild after corpus change)."""
        keep = set(keep_ids)
        stale = [chunk_id for chunk_id in self.ids() if chunk_id not in keep]
        return self.delete_ids(stale)

    def query(
        self,
        embedding: Sequence[float],
        k: int,
        where: Where | None = None,
    ) -> list[Hit]:
        """Nearest neighbours of ``embedding`` (active documents only by default).

        Args:
            embedding: Query vector (same model as the stored vectors).
            k: Number of results.
            where: Metadata filter; defaults to ``{"is_active": True}``.

        Returns:
            Hits ordered by increasing cosine distance.
        """
        if k <= 0 or self.count() == 0:
            return []
        result = self.collection.query(
            query_embeddings=cast(Any, [list(embedding)]),
            n_results=k,
            where=cast(Any, where if where is not None else {"is_active": True}),
            include=["documents", "metadatas", "distances"],
        )
        ids = result["ids"][0]
        documents = (result["documents"] or [[]])[0]
        metadatas = (result["metadatas"] or [[]])[0]
        distances = (result["distances"] or [[]])[0]
        return [
            Hit(
                chunk_id=chunk_id,
                text=documents[i] or "",
                metadata=dict(metadatas[i] or {}),
                distance=float(distances[i]),
            )
            for i, chunk_id in enumerate(ids)
        ]
