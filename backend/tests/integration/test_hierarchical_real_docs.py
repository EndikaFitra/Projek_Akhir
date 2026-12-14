"""TASK-04 AC on the real corpus: hierarchical chunks never span two Pasal."""

import re
from pathlib import Path

import pytest

from rag.chunking.hierarchical import HierarchicalChunker
from rag.corpus.normalizer import normalize_markdown
from rag.corpus.types import CorpusDocument

DOCS = Path(__file__).resolve().parents[3] / "data" / "documents"
PASAL_HEAD = re.compile(r"^#### (Pasal \w+)", re.MULTILINE)

pytestmark = pytest.mark.skipif(not DOCS.is_dir(), reason="data/documents not available")


def test_peraturan_akademik_2024_no_chunk_spans_two_pasal() -> None:
    md = normalize_markdown((DOCS / "peraturan-akademik-2024.md").read_text("utf-8")).markdown
    doc = CorpusDocument(
        doc_id="peraturan-akademik-2024",
        title="Peraturan Akademik 2024",
        category=None,
        year=2024,
        source_file="data/documents/peraturan-akademik-2024.md",
        source_url=None,
        sha256="0" * 64,
        is_regulation=True,
        duplicate_of=None,
        markdown=md,
    )
    chunks = HierarchicalChunker().split(doc)
    for c in chunks:
        body = md[c.metadata["start"] : c.metadata["end"]]
        assert len(set(PASAL_HEAD.findall(body))) <= 1
        assert c.metadata["heading_path"]
        assert c.metadata["n_tokens"] <= 512
    pasal = {c.metadata["pasal"] for c in chunks if c.metadata["pasal"]}
    assert pasal == {f"Pasal {n}" for n in range(1, 39)}
