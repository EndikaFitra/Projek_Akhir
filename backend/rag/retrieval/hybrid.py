"""Hybrid retrieval: dense (Chroma) + sparse (BM25) fused with RRF (§ 6).

Dense and BM25 each return top-20; RRF merges them and the first ``final_k`` chunks are
kept. The same component is used for all three chunking methods (only the collection and
BM25 file differ). ``mode`` supports the ablation runs (``dense`` / ``sparse``).
"""

import asyncio
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from rag.chunking.base import Chunk
from rag.config import RAGConfig
from rag.embedding.embedder import Embedder, get_embedder
from rag.indexing.pipeline import load_chunks
from rag.retrieval.dense import DenseRetriever
from rag.retrieval.rrf import reciprocal_rank_fusion
from rag.retrieval.sparse import SparseRetriever
from rag.stores.bm25_store import BM25Index
from rag.stores.chroma_store import ChromaStore

Mode = Literal["hybrid", "dense", "sparse"]
MODES: tuple[Mode, ...] = ("hybrid", "dense", "sparse")


@dataclass(frozen=True)
class RetrievedChunk:
    """One retrieved chunk with the ranks that produced its RRF score."""

    chunk_id: str
    doc_id: str
    text: str
    metadata: dict[str, Any]
    dense_rank: int | None
    bm25_rank: int | None
    rrf_score: float


@dataclass(frozen=True)
class RetrievalResult:
    """Retrieved chunks plus per-stage latency (milliseconds)."""

    chunks: list[RetrievedChunk]
    latency_ms: dict[str, int]
    mode: str


def _timed(fn: Any, query: str, k: int) -> tuple[list[str], float]:
    started = time.perf_counter()
    ids: list[str] = fn(query, k)
    return ids, (time.perf_counter() - started) * 1000.0


class HybridRetriever:
    """Dense + BM25 retrieval fused with Reciprocal Rank Fusion.

    Args:
        chunks: All chunks of one method (text/metadata for the retrieved ids).
        dense: Dense retriever.
        sparse: Sparse retriever.
        rrf_k: RRF constant.
        final_k: Number of chunks returned after fusion.
        top_k_dense: Dense candidates before fusion.
        top_k_sparse: BM25 candidates before fusion.
    """

    def __init__(
        self,
        chunks: Sequence[Chunk],
        dense: DenseRetriever,
        sparse: SparseRetriever,
        *,
        rrf_k: int = 60,
        final_k: int = 5,
        top_k_dense: int = 20,
        top_k_sparse: int = 20,
    ) -> None:
        self._chunks: Mapping[str, Chunk] = {c.chunk_id: c for c in chunks}
        self.dense = dense
        self.sparse = sparse
        self.rrf_k = rrf_k
        self.final_k = final_k
        self.top_k_dense = top_k_dense
        self.top_k_sparse = top_k_sparse

    @classmethod
    def from_artifacts(
        cls,
        method: str,
        config: RAGConfig | None = None,
        *,
        embedder: Embedder | None = None,
        store: ChromaStore | None = None,
        chunks_dir: Path | None = None,
    ) -> "HybridRetriever":
        """Build from ``artifacts/`` (chunks, BM25 pkl) and the Chroma server.

        Raises:
            FileNotFoundError: If the chunks or the BM25 index have not been built.
        """
        cfg = config or RAGConfig()
        chunks_path = (chunks_dir or cfg.chunks_dir) / f"{method}.jsonl"
        bm25_path = cfg.bm25_dir / f"{method}.pkl"
        if not bm25_path.is_file():
            raise FileNotFoundError(
                f"{bm25_path} tidak ada — jalankan `rag.cli index --method {method}` dulu"
            )
        chunks = load_chunks(chunks_path)
        dense = DenseRetriever(
            store if store is not None else ChromaStore.http(method, cfg),
            embedder
            or get_embedder(cfg.embedding_model, cfg.embedding_device, cfg.embedding_batch_size),
        )
        return cls(
            chunks,
            dense,
            SparseRetriever(BM25Index.load(bm25_path)),
            rrf_k=cfg.rrf_k,
            final_k=cfg.retrieval_final_k,
            top_k_dense=cfg.retrieval_top_k_dense,
            top_k_sparse=cfg.retrieval_top_k_sparse,
        )

    @staticmethod
    def _check_mode(mode: str) -> Mode:
        if mode not in MODES:
            raise ValueError(f"mode {mode!r} tidak dikenal (pilih {', '.join(MODES)})")
        return mode

    def _fuse(
        self, dense_ids: list[str], sparse_ids: list[str], mode: Mode
    ) -> tuple[list[RetrievedChunk], float]:
        started = time.perf_counter()
        rankings: list[list[str]] = []
        if mode in ("hybrid", "dense"):
            rankings.append(dense_ids)
        if mode in ("hybrid", "sparse"):
            rankings.append(sparse_ids)
        fused = reciprocal_rank_fusion(rankings, k=self.rrf_k)[: self.final_k]

        dense_rank = {chunk_id: i for i, chunk_id in enumerate(dense_ids, start=1)}
        bm25_rank = {chunk_id: i for i, chunk_id in enumerate(sparse_ids, start=1)}
        out: list[RetrievedChunk] = []
        for chunk_id, score in fused:
            chunk = self._chunks.get(chunk_id)
            if chunk is None:
                continue
            out.append(
                RetrievedChunk(
                    chunk_id=chunk_id,
                    doc_id=chunk.doc_id,
                    text=chunk.text,
                    metadata=dict(chunk.metadata),
                    dense_rank=dense_rank.get(chunk_id),
                    bm25_rank=bm25_rank.get(chunk_id),
                    rrf_score=score,
                )
            )
        return out, (time.perf_counter() - started) * 1000.0

    def search(self, query: str, *, mode: str = "hybrid") -> RetrievalResult:
        """Run retrieval synchronously.

        Args:
            query: User question.
            mode: ``hybrid`` (default), ``dense`` (ablation) or ``sparse`` (ablation).

        Returns:
            Fused chunks (first ``final_k``) and per-stage latency.
        """
        checked = self._check_mode(mode)
        started = time.perf_counter()
        dense_ids: list[str] = []
        sparse_ids: list[str] = []
        dense_ms = sparse_ms = 0.0
        if checked in ("hybrid", "dense"):
            dense_ids, dense_ms = _timed(self.dense.search, query, self.top_k_dense)
        if checked in ("hybrid", "sparse"):
            sparse_ids, sparse_ms = _timed(self.sparse.search, query, self.top_k_sparse)
        chunks, fuse_ms = self._fuse(dense_ids, sparse_ids, checked)
        return RetrievalResult(
            chunks=chunks,
            latency_ms={
                "dense": round(dense_ms),
                "sparse": round(sparse_ms),
                "fuse": round(fuse_ms),
                "total": round((time.perf_counter() - started) * 1000.0),
            },
            mode=checked,
        )

    async def asearch(self, query: str, *, mode: str = "hybrid") -> RetrievalResult:
        """Async variant: dense and sparse run in parallel threads (RAG_PIPELINE § 6).

        Args:
            query: User question.
            mode: ``hybrid`` (default), ``dense`` or ``sparse``.

        Returns:
            Fused chunks (first ``final_k``) and per-stage latency.
        """
        checked = self._check_mode(mode)
        loop = asyncio.get_running_loop()
        started = time.perf_counter()
        jobs: dict[str, asyncio.Future[tuple[list[str], float]]] = {}
        if checked in ("hybrid", "dense"):
            jobs["dense"] = loop.run_in_executor(
                None, _timed, self.dense.search, query, self.top_k_dense
            )
        if checked in ("hybrid", "sparse"):
            jobs["sparse"] = loop.run_in_executor(
                None, _timed, self.sparse.search, query, self.top_k_sparse
            )
        results = await asyncio.gather(*jobs.values())
        by_name = dict(zip(jobs.keys(), results, strict=True))

        dense_ids, dense_ms = by_name.get("dense", ([], 0.0))
        sparse_ids, sparse_ms = by_name.get("sparse", ([], 0.0))
        chunks, fuse_ms = self._fuse(dense_ids, sparse_ids, checked)
        return RetrievalResult(
            chunks=chunks,
            latency_ms={
                "dense": round(dense_ms),
                "sparse": round(sparse_ms),
                "fuse": round(fuse_ms),
                "total": round((time.perf_counter() - started) * 1000.0),
            },
            mode=checked,
        )
