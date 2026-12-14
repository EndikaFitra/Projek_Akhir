"""Tests for the hierarchical chunker (TASK-04)."""

import re
from pathlib import Path

import pytest

from rag.chunking.base import HeadingContext, count_tokens
from rag.chunking.hierarchical import HierarchicalChunker, context_header, header_segments
from rag.chunking.registry import get_chunker
from rag.config import RAGConfig
from rag.corpus.normalizer import normalize_markdown
from rag.corpus.types import CorpusDocument

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "corpus"
PASAL_HEAD = re.compile(r"^#### (Pasal \w+)", re.MULTILINE)
SMALL = RAGConfig(chunk_size=96, chunk_overlap=8, min_chunk_tokens=16)


def _doc(markdown: str, doc_id: str = "doc", title: str = "Peraturan Akademik") -> CorpusDocument:
    return CorpusDocument(
        doc_id=doc_id,
        title=title,
        category="04_Peraturan",
        year=2024,
        source_file=f"data/documents/{doc_id}.md",
        source_url=None,
        sha256="0" * 64,
        is_regulation=True,
        duplicate_of=None,
        markdown=markdown,
    )


def _fixture_doc(name: str) -> CorpusDocument:
    raw = (FIXTURES / name).read_text(encoding="utf-8")
    return _doc(normalize_markdown(raw).markdown, doc_id=name.removesuffix(".md"))


def _regulation() -> str:
    parts = ["# Pembukaan", "", "Menimbang bahwa perlu peraturan.", ""]
    parts += ["# BAB I KETENTUAN UMUM", "", "## Bagian Kesatu Dasar", ""]
    parts += ["#### Pasal 1 Pengertian", "", "(1) Singkat.", ""]
    parts += ["#### Pasal 2 Panjang", ""]
    for ayat in range(1, 9):
        parts += [f"({ayat}) Mahasiswa " + " ".join(f"kata{ayat}_{i}" for i in range(40)) + ".", ""]
    parts += [
        "# BAB II PENUTUP",
        "",
        "#### Pasal 3 Berlaku",
        "",
        "(1) Berlaku sejak ditetapkan.",
        "",
    ]
    return "\n".join(parts)


DOCS = [
    pytest.param(_doc(_regulation()), id="synthetic"),
    pytest.param(_fixture_doc("pa2024_excerpt.md"), id="pa2024"),
    pytest.param(_fixture_doc("pa2018_excerpt.md"), id="pa2018"),
    pytest.param(_fixture_doc("statuta_excerpt.md"), id="statuta"),
]


def _body(chunk_text: str) -> str:
    return chunk_text.split("\n", 1)[1]


def test_heading_only_pasal_stay_separate() -> None:
    md = "# BAB I A\n\nisi\n\n#### Pasal 5 Cukup jelas\n\n#### Pasal 6 Cukup jelas\n\n"
    md += "#### Pasal 7 Cukup jelas\n"
    chunks = HierarchicalChunker().split(_doc(md))
    for c in chunks:
        assert len(PASAL_HEAD.findall(c.text)) <= 1
    assert {c.metadata["pasal"] for c in chunks} >= {"Pasal 5", "Pasal 6", "Pasal 7"}


def test_long_header_is_compacted() -> None:
    title = "Peraturan " + " ".join(f"panjang{i}" for i in range(30))
    md = "# BAB V KEGIATAN AKADEMIK YANG SANGAT PANJANG SEKALI\n\n#### Pasal 13 Kuliah\n\n"
    md += "(1) " + "isi " * 200 + "\n"
    chunks = HierarchicalChunker(SMALL).split(_doc(md, title=title))
    assert chunks[0].text.startswith("BAB V > Pasal 13\n")
    assert all(c.metadata["n_tokens"] <= SMALL.chunk_size for c in chunks)


def test_header_segments_keep_heading_block_with_body() -> None:
    md = "# BAB I A\n\n## Bagian B\n\n#### Pasal 1 X\n\nisi\n\n#### Pasal 2 Y\n\nisi2\n"
    spans = header_segments(md)
    assert [md[s:e].strip() for s, e in spans] == [
        "# BAB I A\n\n## Bagian B\n\n#### Pasal 1 X\n\nisi",
        "#### Pasal 2 Y\n\nisi2",
    ]


def test_context_header() -> None:
    chunks = HierarchicalChunker().split(_doc(_regulation()))
    pasal3 = next(c for c in chunks if c.metadata["pasal"] == "Pasal 3")
    assert pasal3.text.startswith("Peraturan Akademik > BAB II PENUTUP > Pasal 3 Berlaku\n")
    assert pasal3.metadata["bab"] == "BAB II"
    assert pasal3.metadata["ayat"] == "(1)"


def test_context_header_non_regulation_uses_nearest_heading() -> None:
    doc = _doc("# Jadwal\n\nisi\n\n## Semester Gasal\n\nisi gasal\n", title="Kalender")
    chunks = HierarchicalChunker().split(doc)
    assert chunks[0].text.startswith("Kalender > ")
    assert all(c.metadata["pasal"] is None for c in chunks)
    assert context_header("T", HeadingContext()) == "T"


@pytest.mark.parametrize("doc", DOCS)
@pytest.mark.parametrize("config", [RAGConfig(), SMALL], ids=["512", "96"])
def test_no_chunk_spans_two_pasal(doc: CorpusDocument, config: RAGConfig) -> None:
    for c in HierarchicalChunker(config).split(doc):
        assert len(set(PASAL_HEAD.findall(_body(c.text)))) <= 1
        heads = PASAL_HEAD.findall(_body(c.text))
        if heads:
            assert c.metadata["pasal"] == heads[0]


@pytest.mark.parametrize("doc", DOCS)
@pytest.mark.parametrize("config", [RAGConfig(), SMALL], ids=["512", "96"])
def test_token_limit_and_heading_path(doc: CorpusDocument, config: RAGConfig) -> None:
    chunks = HierarchicalChunker(config).split(doc)
    assert chunks
    assert [c.index for c in chunks] == list(range(len(chunks)))
    for c in chunks:
        assert c.metadata["n_tokens"] == count_tokens(c.text) <= config.chunk_size
        assert c.metadata["heading_path"]
        assert c.method == "hierarchical"


@pytest.mark.parametrize("doc", DOCS)
def test_bodies_cover_document(doc: CorpusDocument) -> None:
    md = doc.markdown
    covered = bytearray(len(md))
    for c in HierarchicalChunker(SMALL).split(doc):
        s, e = c.metadata["start"], c.metadata["end"]
        assert md[s:e] == _body(c.text)
        covered[s:e] = b"\1" * (e - s)
    assert [i for i, ch in enumerate(md) if not ch.isspace() and not covered[i]] == []


def test_oversize_pasal_subsplit_inherits_metadata() -> None:
    chunks = HierarchicalChunker(SMALL).split(_doc(_regulation()))
    pasal2 = [c for c in chunks if c.metadata["pasal"] == "Pasal 2"]
    assert len(pasal2) > 1
    for c in pasal2:
        assert c.metadata["heading_path"] == [
            "BAB I KETENTUAN UMUM",
            "Bagian Kesatu Dasar",
            "Pasal 2 Panjang",
        ]
        assert c.text.startswith("Peraturan Akademik > BAB I KETENTUAN UMUM > Pasal 2 Panjang\n")


def test_small_segment_not_merged_across_pasal() -> None:
    chunks = HierarchicalChunker(SMALL).split(_doc(_regulation()))
    pasal1 = [c for c in chunks if c.metadata["pasal"] == "Pasal 1"]
    assert len(pasal1) == 1
    assert "Pasal 2" not in _body(pasal1[0].text)


def test_registry_and_deterministic() -> None:
    doc = _doc(_regulation())
    assert isinstance(get_chunker("hierarchical"), HierarchicalChunker)
    assert HierarchicalChunker().split(doc) == HierarchicalChunker().split(doc)
