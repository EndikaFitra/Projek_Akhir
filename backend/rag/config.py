"""Configuration for the offline RAG pipeline (`rag/`).

`rag/` must not import `app/`, so path defaults are resolved here independently of
`app.core.config.Settings`. Later tasks extend `RAGConfig` with chunking/retrieval knobs.
"""

import os
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent


def _default_artifacts_dir() -> Path:
    """Return `$ARTIFACTS_DIR` (relative → against `backend/`) or `<repo>/artifacts`."""
    raw = os.environ.get("ARTIFACTS_DIR", "").strip()
    if not raw:
        return REPO_ROOT / "artifacts"
    path = Path(raw)
    return path if path.is_absolute() else (BACKEND_DIR / path).resolve()


def _default_embedding_model() -> str:
    """Return `$EMBEDDING_MODEL` or ``BAAI/bge-m3``."""
    return os.environ.get("EMBEDDING_MODEL", "").strip() or "BAAI/bge-m3"


def _default_embedding_device() -> str:
    """Return `$EMBEDDING_DEVICE`, else ``cuda`` when available, else ``cpu``."""
    raw = os.environ.get("EMBEDDING_DEVICE", "").strip()
    if raw:
        return raw
    try:
        import torch
    except ImportError:
        return "cpu"
    return "cuda" if torch.cuda.is_available() else "cpu"


def _default_chroma_host() -> str:
    """Return `$CHROMA_HOST` or ``localhost``."""
    return os.environ.get("CHROMA_HOST", "").strip() or "localhost"


def _default_llm_base_url() -> str:
    """Return `$LLM_BASE_URL` or the OpenAI default."""
    return os.environ.get("LLM_BASE_URL", "").strip() or "https://api.openai.com/v1"


def _default_llm_api_key() -> str:
    """Return `$LLM_API_KEY` (empty when unset)."""
    return os.environ.get("LLM_API_KEY", "").strip()


def _default_llm_model() -> str:
    """Return `$LLM_MODEL` or ``gpt-4o-mini``."""
    return os.environ.get("LLM_MODEL", "").strip() or "gpt-4o-mini"


def _default_llm_timeout() -> float:
    """Return `$LLM_TIMEOUT_SECONDS` or ``60`` seconds."""
    raw = os.environ.get("LLM_TIMEOUT_SECONDS", "").strip()
    try:
        return float(raw) if raw else 60.0
    except ValueError:
        return 60.0


def _default_llm_max_retries() -> int:
    """Return `$LLM_MAX_RETRIES` or ``2``."""
    raw = os.environ.get("LLM_MAX_RETRIES", "").strip()
    try:
        return int(raw) if raw else 2
    except ValueError:
        return 2


def _default_chroma_port() -> int:
    """Return `$CHROMA_PORT` or ``8001`` (docker compose maps 8001 → 8000)."""
    raw = os.environ.get("CHROMA_PORT", "").strip()
    try:
        return int(raw) if raw else 8001
    except ValueError:
        return 8001


class RAGConfig(BaseModel):
    """Paths and parameters for the offline RAG pipeline.

    Attributes:
        repo_root: Base directory used to render `source_file` / `source_dir` as relative paths.
        documents_dir: Directory with the source `*.md` documents (read-only).
        manifest_path: `data/manifest.json` with source metadata.
        by_type_dir: `data/documents_by_type/` whose folder names are the categories.
        artifacts_dir: Root directory for derived outputs.
        chunk_size: Maximum chunk size in ``cl100k_base`` tokens (all methods).
        chunk_overlap: Token overlap of recursive (sub-)splits.
        min_chunk_tokens: Chunks below this size are merged into a neighbour.
        embedding_model: Sentence-transformers model id (`$EMBEDDING_MODEL`).
        embedding_device: Torch device for the embedder (`$EMBEDDING_DEVICE`).
        embedding_batch_size: Encoding batch size.
        semantic_breakpoint_type: `SemanticChunker` breakpoint threshold type.
        semantic_breakpoint_amount: `SemanticChunker` breakpoint threshold amount.
        semantic_buffer_size: Neighbouring sentences combined on each side before embedding.
    """

    model_config = ConfigDict(frozen=True)

    repo_root: Path = REPO_ROOT
    documents_dir: Path = REPO_ROOT / "data" / "documents"
    manifest_path: Path = REPO_ROOT / "data" / "manifest.json"
    by_type_dir: Path = REPO_ROOT / "data" / "documents_by_type"
    artifacts_dir: Path = Field(default_factory=_default_artifacts_dir)
    # Chunking (RAG_PIPELINE § 2, identical limits for all methods — § 2.4).
    chunk_size: int = 512
    chunk_overlap: int = 64
    min_chunk_tokens: int = 32
    # Embedding (RAG_PIPELINE § 3) — shared by semantic chunking and retrieval.
    embedding_model: str = Field(default_factory=_default_embedding_model)
    embedding_device: str = Field(default_factory=_default_embedding_device)
    embedding_batch_size: int = 32
    # Semantic chunking (RAG_PIPELINE § 2.3).
    semantic_breakpoint_type: str = "percentile"
    semantic_breakpoint_amount: float = 95.0
    semantic_buffer_size: int = 1
    # Indexing (RAG_PIPELINE § 4-5).
    chroma_host: str = Field(default_factory=_default_chroma_host)
    chroma_port: int = Field(default_factory=_default_chroma_port)
    chroma_batch_size: int = 256
    bm25_k1: float = 1.5
    bm25_b: float = 0.75
    # Retrieval (RAG_PIPELINE § 6) — identical for all chunking methods.
    retrieval_top_k_dense: int = 20
    retrieval_top_k_sparse: int = 20
    retrieval_final_k: int = 5
    rrf_k: int = 60
    # Generation (RAG_PIPELINE § 8-9).
    llm_base_url: str = Field(default_factory=_default_llm_base_url)
    llm_api_key: str = Field(default_factory=_default_llm_api_key)
    llm_model: str = Field(default_factory=_default_llm_model)
    llm_temperature: float = 0.0
    llm_seed: int = 42
    llm_timeout: float = Field(default_factory=_default_llm_timeout)
    llm_max_retries: int = Field(default_factory=_default_llm_max_retries)

    @property
    def corpus_dir(self) -> Path:
        """Default output directory of `rag.cli normalize`."""
        return self.artifacts_dir / "corpus"

    @property
    def chunks_dir(self) -> Path:
        """Default output directory of `rag.cli chunk`."""
        return self.artifacts_dir / "chunks"

    @property
    def bm25_dir(self) -> Path:
        """Directory of the persisted BM25 indexes."""
        return self.artifacts_dir / "bm25"

    @property
    def index_dir(self) -> Path:
        """Directory of the indexing manifest."""
        return self.artifacts_dir / "index"
