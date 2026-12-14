"""Real-corpus retrieval checks (slow: needs `rag.cli index`, Chroma and bge-m3)."""

import statistics
import time

import chromadb
import pytest

from rag.config import RAGConfig
from rag.retrieval.hybrid import HybridRetriever

pytestmark = pytest.mark.slow

QUERIES = [
    "Bagaimana prosedur cuti akademik mahasiswa?",
    "Apa syarat pengajuan beasiswa?",
    "Pasal 12",
    "Bagaimana sanksi pelanggaran kode etik?",
    "Berapa lama masa studi maksimal?",
]


def _retriever(method: str = "hierarchical") -> HybridRetriever:
    cfg = RAGConfig()
    if not (cfg.bm25_dir / f"{method}.pkl").is_file():
        pytest.skip(f"indeks BM25 {method} belum ada — jalankan `rag.cli index` dulu")
    try:
        chromadb.HttpClient(host=cfg.chroma_host, port=cfg.chroma_port).heartbeat()
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"Chroma tidak tersedia: {exc}")
    return HybridRetriever.from_artifacts(method, cfg)


def test_pasal_12_in_top5_via_sparse() -> None:
    result = _retriever().search("Pasal 12", mode="sparse")

    pasal = [c.metadata.get("pasal") for c in result.chunks]
    assert any(value == "Pasal 12" for value in pasal), pasal


def test_hybrid_latency_p95_under_500ms() -> None:
    retriever = _retriever()
    retriever.search(QUERIES[0])  # warm up (lazy model load + Chroma connection)

    latencies: list[float] = []
    for _ in range(4):
        for query in QUERIES:
            started = time.perf_counter()
            retriever.search(query)
            latencies.append((time.perf_counter() - started) * 1000.0)

    ordered = sorted(latencies)
    p95 = ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]
    print(f"\nretrieval latency: mean={statistics.fmean(latencies):.0f}ms p95={p95:.0f}ms")
    assert p95 <= 500.0
