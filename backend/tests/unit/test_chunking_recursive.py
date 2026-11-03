"""Tests for rag.chunking base contract and recursive chunker (TASK-03)."""

import itertools
import re
from pathlib import Path

import pytest

from rag.chunking.base import (
    HeadingMap,
    count_tokens,
    first_ayat,
    locate_pieces,
    make_chunk_id,
    merge_small_spans,
)
from rag.chunking.recursive import RecursiveChunker
from rag.chunking.registry import available, get_chunker
from rag.config import RAGConfig
from rag.corpus.normalizer import normalize_markdown
from rag.corpus.types import CorpusDocument

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "corpus"
REQUIRED_KEYS = {
    "title",
    "category",
    "year",
    "source_url",
    "heading_path",
    "bab",
    "pasal",
    "ayat",
    "n_tokens",
}


def _doc(markdown: str, doc_id: str = "doc") -> CorpusDocument:
    return CorpusDocument(
        doc_id=doc_id,
        title="Judul",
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


def _long_regulation() -> str:
    parts = ["# BAB I KETENTUAN UMUM", ""]
    for n in range(1, 9):
        parts += [f"#### Pasal {n} Judul {n}", ""]
        for ayat in range(1, 7):
            body = " ".join(f"kata{n}_{ayat}_{i}" for i in range(60))
            parts += [f"({ayat}) Mahasiswa wajib {body}.", ""]
    return "\n".join(parts) + "\n"


def _repetitive_regulation() -> str:
    # Repeated identical blocks (as in OCR'd stamps/tables) must not misplace offsets.
    block = "\n".join(["Kepala Bagian Akademik"] * 30)
    tail = "\n\n".join(f"({i}) Ketentuan berbeda nomor {i} " + "isi " * 20 for i in range(1, 8))
    return (
        f"# BAB I UMUM\n\n#### Pasal 1 Arti\n\n{block}\n\n{tail}\n\n{block}\n\n"
        f"#### Pasal 2 Akhir\n\n{tail}\n"
    )


SMALL = RAGConfig(chunk_size=64, chunk_overlap=8)
DOCS = [
    pytest.param(_doc(_long_regulation()), id="synthetic-long"),
    pytest.param(_doc(_repetitive_regulation()), id="synthetic-repeated"),
    pytest.param(_fixture_doc("pa2024_excerpt.md"), id="pa2024"),
    pytest.param(_fixture_doc("pa2018_excerpt.md"), id="pa2018"),
    pytest.param(_fixture_doc("statuta_excerpt.md"), id="statuta"),
]


# --- base helpers -----------------------------------------------------------


def test_chunk_id_deterministic_and_sensitive() -> None:
    a = make_chunk_id("d", "recursive", 0, "teks")
    assert a == make_chunk_id("d", "recursive", 0, "teks")
    assert len(a) == 16
    assert a != make_chunk_id("d", "recursive", 1, "teks")
    assert a != make_chunk_id("d", "semantic", 0, "teks")


def test_count_tokens_handles_special_tokens() -> None:
    assert count_tokens("<|endoftext|> Pasal 1") > 0


def test_first_ayat() -> None:
    assert first_ayat("Isi\n(2) Mahasiswa\n(3) Dosen") == "(2)"
    assert first_ayat("tanpa ayat (1) di tengah") is None


def test_heading_map_context() -> None:
    md = (
        "# Pembukaan\n\nx\n\n# BAB I UMUM\n\n## Bagian Kesatu Dasar\n\n#### Pasal 1 Arti\n\n(1) a\n"
    )
    hm = HeadingMap(md)
    assert hm.context_at(md.index("x")).heading_path == ("Pembukaan",)
    ctx = hm.context_at(md.index("(1) a"))
    assert ctx.heading_path == ("BAB I UMUM", "Bagian Kesatu Dasar", "Pasal 1 Arti")
    assert ctx.bab == "BAB I"
    assert ctx.pasal == "Pasal 1"
    assert hm.context_at(0).pasal is None


def test_heading_map_pops_sibling_pasal() -> None:
    md = "# BAB I A\n\n#### Pasal 1 X\n\nisi\n\n#### Pasal 2 Y\n\nisi2\n\n# BAB II B\n\nisi3\n"
    hm = HeadingMap(md)
    assert hm.context_at(md.index("isi2")).heading_path == ("BAB I A", "Pasal 2 Y")
    ctx = hm.context_at(md.index("isi3"))
    assert ctx == type(ctx)(("BAB II B",), "BAB II", None)


def test_locate_pieces_with_overlap_and_repeats() -> None:
    text = "aa bb aa bb aa"
    assert locate_pieces(text, ["aa bb", "bb aa", "aa bb", "aa"]) == [0, 3, 6, 12]
    with pytest.raises(ValueError):
        locate_pieces(text, ["zz"])


def test_locate_pieces_skips_occurrence_inside_previous_piece() -> None:
    # "5" also occurs inside the first piece; the real one is after it.
    text = "Nomor 4596);\n\n5. Peraturan"
    assert locate_pieces(text, ["Nomor 4596);", "5", ". Peraturan"]) == [0, 14, 15]


def test_merge_small_spans() -> None:
    text = "satu dua tiga empat lima enam tujuh delapan sembilan sepuluh"
    spans = [(0, 4), (5, 60)]
    assert merge_small_spans(text, spans, min_tokens=3, max_tokens=100) == [(0, 60)]
    # Does not merge when the result would exceed max_tokens.
    assert merge_small_spans(text, spans, min_tokens=3, max_tokens=5) == spans


def test_small_chunks_merged_when_possible() -> None:
    chunks = RecursiveChunker(RAGConfig(chunk_size=64, chunk_overlap=8, min_chunk_tokens=16)).split(
        _doc(_long_regulation())
    )
    assert all(c.metadata["n_tokens"] >= 16 for c in chunks[:-1])


# --- registry ---------------------------------------------------------------


def test_registry() -> None:
    assert "recursive" in available()
    assert isinstance(get_chunker("recursive"), RecursiveChunker)
    with pytest.raises(KeyError):
        get_chunker("nope")


# --- recursive chunker AC ---------------------------------------------------


@pytest.mark.parametrize("doc", DOCS)
@pytest.mark.parametrize("config", [RAGConfig(), SMALL], ids=["512", "64"])
def test_chunks_within_token_limit(doc: CorpusDocument, config: RAGConfig) -> None:
    chunks = RecursiveChunker(config).split(doc)
    assert chunks
    for c in chunks:
        assert c.metadata["n_tokens"] == count_tokens(c.text)
        assert c.metadata["n_tokens"] <= config.chunk_size


@pytest.mark.parametrize("doc", DOCS)
def test_chunks_cover_whole_text(doc: CorpusDocument) -> None:
    """Union of chunk spans (overlap removed) covers every non-whitespace character."""
    md = doc.markdown
    covered = [False] * len(md)
    for c in RecursiveChunker(SMALL).split(doc):
        start = c.metadata["start"]
        assert md[start : start + len(c.text)] == c.text
        for i in range(start, start + len(c.text)):
            covered[i] = True
    missing = [i for i, ch in enumerate(md) if not ch.isspace() and not covered[i]]
    assert missing == []


@pytest.mark.parametrize("doc", DOCS)
def test_pasal_metadata_matches_enclosing_heading(doc: CorpusDocument) -> None:
    md = doc.markdown
    pasal_heads = [
        (m.start(), f"Pasal {m.group(1)}") for m in re.finditer(r"^#### Pasal (\w+)", md, re.M)
    ]
    bab_heads = [m.start() for m in re.finditer(r"^# ", md, re.M)]
    assert pasal_heads
    checked = 0
    for c in RecursiveChunker(SMALL).split(doc):
        start = c.metadata["start"]
        while start < len(md) and md[start].isspace():
            start += 1
        last_pasal = [p for p in pasal_heads if p[0] <= start]
        last_bab = max((b for b in bab_heads if b <= start), default=-1)
        if last_pasal and last_pasal[-1][0] > last_bab:
            assert c.metadata["pasal"] == last_pasal[-1][1]
            checked += 1
        else:
            assert c.metadata["pasal"] is None
    assert checked > 0


@pytest.mark.parametrize("doc", DOCS)
def test_metadata_and_ids(doc: CorpusDocument) -> None:
    chunks = RecursiveChunker(SMALL).split(doc)
    assert [c.index for c in chunks] == list(range(len(chunks)))
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    for c in chunks:
        assert set(c.metadata) >= REQUIRED_KEYS
        assert c.method == "recursive"
        assert c.doc_id == doc.doc_id
        assert c.metadata["title"] == "Judul"
        assert isinstance(c.metadata["heading_path"], list)


def test_deterministic() -> None:
    doc = _doc(_long_regulation())
    a = RecursiveChunker(SMALL).split(doc)
    b = RecursiveChunker(SMALL).split(doc)
    assert a == b


def test_overlap_present_between_consecutive_chunks() -> None:
    chunks = RecursiveChunker(SMALL).split(_doc(_long_regulation()))
    overlaps = sum(
        1
        for prev, cur in itertools.pairwise(chunks)
        if cur.metadata["start"] < prev.metadata["start"] + len(prev.text)
    )
    assert overlaps > 0


def test_non_regulation_has_no_pasal() -> None:
    doc = _doc("# Laporan\n\nIsi laporan kegiatan.\n\n## Penutup\n\nSelesai.\n")
    chunks = RecursiveChunker().split(doc)
    assert len(chunks) == 1
    assert chunks[0].metadata["pasal"] is None
    assert chunks[0].metadata["bab"] is None
