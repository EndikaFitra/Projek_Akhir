"""Sparse (BM25) retrieval (docs/RAG_PIPELINE.md § 5, § 6)."""

from collections.abc import Collection
from dataclasses import dataclass

from rag.stores.bm25_store import BM25Index


@dataclass(frozen=True)
class SparseRetriever:
    """BM25 search over the persisted index of one chunking method.

    Args:
        index: Loaded `BM25Index`.
        allowed: If given, only these chunk ids are eligible (active documents).
    """

    index: BM25Index
    allowed: Collection[str] | None = None

    def search(self, query: str, k: int) -> list[str]:
        """Chunk ids of the top-``k`` BM25 matches, highest score first."""
        if k <= 0:
            return []
        return [chunk_id for chunk_id, _ in self.index.search(query, k, allowed=self.allowed)]
