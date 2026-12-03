"""Dense retrieval over ChromaDB (docs/RAG_PIPELINE.md § 4, § 6)."""

from dataclasses import dataclass

from rag.embedding.embedder import Embedder
from rag.stores.chroma_store import ChromaStore


@dataclass(frozen=True)
class DenseRetriever:
    """Embed the query and fetch its nearest active chunks from Chroma.

    Args:
        store: Collection of one chunking method.
        embedder: Same model that produced the stored vectors (bge-m3).
    """

    store: ChromaStore
    embedder: Embedder

    def search(self, query: str, k: int) -> list[str]:
        """Chunk ids of the ``k`` nearest active chunks, closest first."""
        if k <= 0:
            return []
        vector = self.embedder.embed_query(query)
        return [hit.chunk_id for hit in self.store.query(vector, k)]
