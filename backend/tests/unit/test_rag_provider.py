"""Unit tests for the API-side RAG wiring (no models, no database)."""

from pathlib import Path

from app.core import runtime
from app.core.config import Settings
from app.models.enums import ChunkMethod
from app.services.rag_pipeline import _load_or_build_bm25, active_method, rag_config
from rag.chunking.base import Chunk
from rag.config import RAGConfig


def settings(tmp_path: Path, **overrides: object) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        ARTIFACTS_DIR=tmp_path / "artifacts",
        **overrides,
    )


def chunk(index: int, text: str) -> Chunk:
    return Chunk(
        chunk_id=f"dok-{index}",
        doc_id="dok",
        method="hierarchical",
        index=index,
        text=text,
        metadata={"pasal": f"Pasal {index}"},
    )


def test_rag_config_reads_the_environment(tmp_path: Path) -> None:
    config = rag_config(
        settings(
            tmp_path,
            EMBEDDING_MODEL="fake-embedder",
            LLM_MODEL="fake-llm",
            RETRIEVAL_FINAL_K=3,
            RRF_K=42,
            LLM_API_KEY="secret",
        )
    )

    assert isinstance(config, RAGConfig)
    assert config.artifacts_dir == tmp_path / "artifacts"
    assert config.embedding_model == "fake-embedder"
    assert config.llm_model == "fake-llm"
    assert config.retrieval_final_k == 3
    assert config.rrf_k == 42
    assert config.llm_api_key == "secret"


def test_active_method_follows_the_setting(tmp_path: Path) -> None:
    assert active_method(settings(tmp_path)) is ChunkMethod.HIERARCHICAL
    assert (
        active_method(settings(tmp_path, ACTIVE_CHUNKING_METHOD="semantic")) is ChunkMethod.SEMANTIC
    )


def test_runtime_override_wins_over_the_environment(tmp_path: Path) -> None:
    runtime.set_active_method(ChunkMethod.SEMANTIC)
    try:
        assert active_method(settings(tmp_path)) is ChunkMethod.SEMANTIC
    finally:
        runtime.reset()


def test_bm25_is_built_once_then_loaded_from_disk(tmp_path: Path) -> None:
    config = RAGConfig(artifacts_dir=tmp_path / "artifacts")
    path = config.bm25_dir / "hierarchical.pkl"
    chunks = [
        chunk(0, "cuti akademik dua semester"),
        chunk(1, "sanksi akademik"),
        chunk(2, "beasiswa prestasi"),
    ]

    built = _load_or_build_bm25(path, "hierarchical", chunks, config)
    stamp = path.stat().st_mtime_ns
    loaded = _load_or_build_bm25(path, "hierarchical", chunks, config)

    assert path.is_file()
    assert len(built) == len(loaded) == 3
    assert path.stat().st_mtime_ns == stamp
    assert loaded.search("cuti", 1)


def test_unreadable_bm25_file_is_rebuilt(tmp_path: Path) -> None:
    config = RAGConfig(artifacts_dir=tmp_path / "artifacts")
    path = config.bm25_dir / "hierarchical.pkl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"not a pickle")

    index = _load_or_build_bm25(path, "hierarchical", [chunk(0, "cuti akademik")], config)

    assert len(index) == 1
    assert path.read_bytes() != b"not a pickle"
