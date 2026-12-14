"""TASK-05 AC with the real embedding model (bge-m3): slow, excluded by default."""

from pathlib import Path

import pytest

from rag.chunking.semantic import SemanticChunker
from rag.config import RAGConfig
from rag.corpus.normalizer import normalize_markdown
from rag.corpus.types import CorpusDocument

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "corpus" / "pa2024_excerpt.md"

pytestmark = pytest.mark.slow


def test_semantic_chunks_with_bge_m3() -> None:
    md = normalize_markdown(FIXTURE.read_text(encoding="utf-8")).markdown
    doc = CorpusDocument(
        doc_id="pa2024_excerpt",
        title="Peraturan Akademik 2024",
        category=None,
        year=2024,
        source_file="tests/fixtures/corpus/pa2024_excerpt.md",
        source_url=None,
        sha256="0" * 64,
        is_regulation=True,
        duplicate_of=None,
        markdown=md,
    )
    cfg = RAGConfig()
    chunks = SemanticChunker(cfg).split(doc)
    assert len(chunks) > 1
    for c in chunks:
        assert c.text.strip()
        assert 0 < c.metadata["n_tokens"] <= cfg.chunk_size
        assert md[c.metadata["start"] : c.metadata["end"]] == c.text
    assert any(c.metadata["pasal"] for c in chunks)
