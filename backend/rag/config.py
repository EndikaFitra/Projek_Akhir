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


class RAGConfig(BaseModel):
    """Paths and parameters for the offline RAG pipeline.

    Attributes:
        repo_root: Base directory used to render `source_file` / `source_dir` as relative paths.
        documents_dir: Directory with the source `*.md` documents (read-only).
        manifest_path: `data/manifest.json` with source metadata.
        by_type_dir: `data/documents_by_type/` whose folder names are the categories.
        artifacts_dir: Root directory for derived outputs.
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

    @property
    def corpus_dir(self) -> Path:
        """Default output directory of `rag.cli normalize`."""
        return self.artifacts_dir / "corpus"
