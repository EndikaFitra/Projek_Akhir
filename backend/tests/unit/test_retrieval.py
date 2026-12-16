"""Tests for dense, sparse and hybrid retrieval (no model download)."""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from rag.chunking.base import Chunk
from rag.retrieval.dense import DenseRetriever
from rag.retrieval.hybrid import HybridRetriever
from rag.retrieval.sparse import SparseRetriever
from rag.stores.bm25_store import build_index
from rag.stores.chroma_store import Hit


def make_chunk(chunk_id: str, text: str, *, pasal: str | None = None) -> Chunk:
    return Chunk(
        chunk_id=chunk_id,
        doc_id="doc",
        method="recursive",
        index=0,
        text=text,
        metadata={"pasal": pasal, "n_tokens": len(text.split())},
    )


class StubEmbedder:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def embed_query(self, text: str) -> list[float]:
        self.queries.append(text)
        return [1.0, 0.0, 0.0]


class StubStore:
    def __init__(self, hits: list[Hit]) -> None:
        self.hits = hits
        self.calls: list[tuple[list[float], int]] = []

    def query(self, embedding: list[float], k: int) -> list[Hit]:
        self.calls.append((list(embedding), k))
        return self.hits[:k]


@dataclass
class StubSearcher:
    ids: list[str]

    def __post_init__(self) -> None:
        self.calls: list[tuple[str, int]] = []

    def search(self, query: str, k: int) -> list[str]:
        self.calls.append((query, k))
        return self.ids[:k]


def hit(chunk_id: str) -> Hit:
    return Hit(chunk_id=chunk_id, text="", metadata={}, distance=0.1)


def test_dense_retriever_embeds_query_and_returns_ids() -> None:
    embedder = StubEmbedder()
    store = StubStore([hit("a"), hit("b")])
    retriever = DenseRetriever(store=store, embedder=embedder)  # type: ignore[arg-type]

    assert retriever.search("cuti akademik", 2) == ["a", "b"]
    assert embedder.queries == ["cuti akademik"]
    assert store.calls == [([1.0, 0.0, 0.0], 2)]


def test_dense_retriever_k_zero_does_not_embed() -> None:
    embedder = StubEmbedder()
    retriever = DenseRetriever(store=StubStore([]), embedder=embedder)  # type: ignore[arg-type]
    assert retriever.search("apa saja", 0) == []
    assert embedder.queries == []


def test_sparse_retriever_finds_pasal_12_in_top5() -> None:
    chunks = [
        make_chunk("p11", "Pasal 11 mengatur beasiswa mahasiswa berprestasi.", pasal="Pasal 11"),
        make_chunk("p12", "Pasal 12 mengatur cuti akademik mahasiswa.", pasal="Pasal 12"),
        make_chunk("p13", "Pasal 13 mengatur sanksi akademik.", pasal="Pasal 13"),
    ]
    index = build_index("recursive", chunks)
    retriever = SparseRetriever(index)

    top = retriever.search("Pasal 12", 5)

    assert top[:5].index("p12") >= 0
    assert top[0] == "p12"


def test_sparse_retriever_respects_allowed_and_k() -> None:
    chunks = [
        make_chunk("p1", "cuti akademik mahasiswa"),
        make_chunk("p2", "cuti akademik dosen"),
    ]
    retriever = SparseRetriever(build_index("recursive", chunks), allowed={"p2"})
    assert retriever.search("cuti", 5) == ["p2"]
    assert retriever.search("cuti", 0) == []


@pytest.fixture
def hybrid() -> HybridRetriever:
    chunks = [make_chunk("a", "satu"), make_chunk("b", "dua"), make_chunk("c", "tiga")]
    return HybridRetriever(
        chunks,
        dense=StubSearcher(["a", "b"]),  # type: ignore[arg-type]
        sparse=StubSearcher(["b", "c"]),  # type: ignore[arg-type]
        rrf_k=60,
        final_k=5,
        top_k_dense=20,
        top_k_sparse=20,
    )


def test_hybrid_fuses_with_rrf(hybrid: HybridRetriever) -> None:
    result = hybrid.search("pertanyaan")

    assert [c.chunk_id for c in result.chunks] == ["b", "a", "c"]
    assert result.chunks[0].dense_rank == 2
    assert result.chunks[0].bm25_rank == 1
    assert result.chunks[1].bm25_rank is None
    assert result.chunks[0].rrf_score == pytest.approx(1 / 62 + 1 / 61)
    assert result.chunks[0].text == "dua"
    assert result.mode == "hybrid"
    assert set(result.latency_ms) == {"dense", "sparse", "fuse", "total"}


def test_hybrid_respects_final_k() -> None:
    chunks = [make_chunk("a", "satu"), make_chunk("b", "dua"), make_chunk("c", "tiga")]
    retriever = HybridRetriever(
        chunks,
        dense=StubSearcher(["a", "b"]),  # type: ignore[arg-type]
        sparse=StubSearcher(["b", "c"]),  # type: ignore[arg-type]
        final_k=2,
    )
    assert [c.chunk_id for c in retriever.search("q").chunks] == ["b", "a"]


def test_dense_and_sparse_ablation_modes(hybrid: HybridRetriever) -> None:
    dense_only = hybrid.search("q", mode="dense")
    sparse_only = hybrid.search("q", mode="sparse")

    assert [c.chunk_id for c in dense_only.chunks] == ["a", "b"]
    assert [c.chunk_id for c in sparse_only.chunks] == ["b", "c"]
    assert dense_only.chunks[0].bm25_rank is None
    assert sparse_only.chunks[0].dense_rank is None


def test_unknown_mode(hybrid: HybridRetriever) -> None:
    with pytest.raises(ValueError, match="tidak dikenal"):
        hybrid.search("q", mode="bm25")


def test_async_matches_sync(hybrid: HybridRetriever) -> None:
    sync = hybrid.search("pertanyaan")
    async_result = asyncio.run(hybrid.asearch("pertanyaan"))

    assert [c.chunk_id for c in async_result.chunks] == [c.chunk_id for c in sync.chunks]
    assert [c.rrf_score for c in async_result.chunks] == [c.rrf_score for c in sync.chunks]


def test_async_dense_only_does_not_call_sparse(hybrid: HybridRetriever) -> None:
    asyncio.run(hybrid.asearch("q", mode="dense"))
    sparse: Any = hybrid.sparse
    assert sparse.calls == []


def test_from_artifacts_missing_index(tmp_path: Path) -> None:
    from rag.config import RAGConfig

    cfg = RAGConfig(artifacts_dir=tmp_path)
    with pytest.raises(FileNotFoundError, match=r"rag\.cli index"):
        HybridRetriever.from_artifacts("recursive", cfg)
