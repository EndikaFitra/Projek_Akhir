"""Unit tests for rag.corpus.normalizer (TASK-02)."""

from pathlib import Path

import pytest

from rag.corpus._clean import clean_text, table_to_text
from rag.corpus.normalizer import normalize_markdown

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "corpus"
ALL_FIXTURES = sorted(FIXTURES.glob("*.md"))


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _headings(markdown: str) -> list[str]:
    return [line for line in markdown.splitlines() if line.startswith("#")]


# --- cleaning ---------------------------------------------------------------


def test_images_tags_and_page_numbers_removed() -> None:
    md = normalize_markdown(_read("synthetic_misc.md")).markdown
    assert "images/" not in md
    assert "<" not in md
    assert "Peserta hadir lengkap & tepat waktu." in md
    lines = md.splitlines()
    for page in ("12", "- 3 -", "Halaman 2 dari 5"):
        assert page not in lines


def test_table_converted_to_pipe_lines() -> None:
    result = normalize_markdown(_read("synthetic_misc.md"))
    assert result.stats.tables_converted == 1
    assert "No | Nama" in result.markdown
    assert "1 | Budi Santoso" in result.markdown
    assert "2 | Siti" in result.markdown


def test_table_parser_tolerates_unclosed_tags_and_drops_empty_rows() -> None:
    html = "<table><tr><td>a<td>b<tr><td></td></tr><tr><td>c</td>"
    assert table_to_text(html) == "a | b\nc"


def test_blank_runs_collapsed() -> None:
    text, _ = clean_text("a\n\n\n\n\nb")
    assert text == "a\n\nb"


# --- non-regulation documents ----------------------------------------------


def test_non_regulation_levels_reranked() -> None:
    result = normalize_markdown(_read("synthetic_misc.md"))
    assert _headings(result.markdown) == ["# Laporan Kegiatan", "## Ringkasan", "## Penutup"]
    assert result.stats.pasal_numbers == ()
    assert not result.stats.has_preamble
    assert result.first_heading == "Laporan Kegiatan"


# --- regulation hierarchy ---------------------------------------------------


def test_pa2024_split_titles_merged() -> None:
    heads = _headings(normalize_markdown(_read("pa2024_excerpt.md")).markdown)
    assert "# BAB II PROGRAM PENDIDIKAN" in heads
    assert "#### Pasal 2 Penyelenggaraan Program Pendidikan" in heads


def test_pa2024_level1_pasal_releveled() -> None:
    heads = _headings(normalize_markdown(_read("pa2024_excerpt.md")).markdown)
    assert "#### Pasal 7 Pemenuhan Beban Belajar" in heads


def test_preamble_section_and_demotion() -> None:
    result = normalize_markdown(_read("pa2024_excerpt.md"))
    heads = _headings(result.markdown)
    assert heads[0] == "# Pembukaan"
    assert heads[1] == "# BAB I KETENTUAN UMUM"
    assert result.stats.has_preamble
    assert "Menimbang" in result.markdown
    # Non-structural heading inside the body becomes a paragraph.
    assert "Dalam peraturan ini yang dimaksud dengan:" in result.markdown
    assert not any("Dalam peraturan ini" in h for h in heads)
    assert result.stats.headings_demoted >= 1


def test_pa2024_missing_pasal_17_inferred_at_ayat_restart() -> None:
    result = normalize_markdown(_read("pa2024_excerpt.md"))
    assert result.stats.inferred_pasal == ("17",)
    md = result.markdown
    pos = md.index("#### Pasal 17\n")
    assert md.index("#### Pasal 16 Mahasiswa Baru") < pos
    assert md[pos:].split("\n\n")[1].startswith("(1) Mahasiswa harus mendaftar ulang")


def test_pa2018_plain_pasal_line_promoted_with_title() -> None:
    heads = _headings(normalize_markdown(_read("pa2018_excerpt.md")).markdown)
    assert "#### Pasal 12 Bentuk Kegiatan Akademik" in heads
    assert "#### Pasal 1 Pengertian Umum" in heads


def test_embedded_pasal_split_from_headings() -> None:
    result = normalize_markdown(_read("synthetic_embedded.md"))
    heads = _headings(result.markdown)
    assert "# BAB II SANKSI" in heads
    assert "#### Pasal 2 Jenis Sanksi" in heads
    assert "#### Pasal 3 Pencabutan Status Kemahasiswaan" in heads
    assert "#### Pasal 4 Ketentuan Penutup" in heads
    assert "8) Sanksi administratif lain sesuai ketentuan" in result.markdown
    assert result.stats.pasal_numbers == ("1", "2", "3", "4")
    assert result.stats.pasal_gaps == ()


def test_inline_pasal_reference_is_not_a_heading() -> None:
    md = normalize_markdown(_read("synthetic_embedded.md")).markdown
    assert "(1) Pencabutan ditetapkan Direktur sesuai Pasal 2 ayat (1)." in md
    assert not any("ayat" in h for h in _headings(md))


def test_inline_reference_line_not_promoted() -> None:
    raw = "## Pasal 1 Umum\n\n(1) Isi.\n\nPasal 15 ayat (1) berlaku.\n\n## Pasal 2 Lain\n"
    result = normalize_markdown(raw)
    assert result.stats.pasal_numbers == ("1", "2")


def test_statuta_excerpt_contiguous() -> None:
    stats = normalize_markdown(_read("statuta_excerpt.md")).stats
    assert stats.pasal_numbers == ("1", "2", "3")
    assert stats.inferred_pasal == ()
    assert stats.bab_count == 2


def test_gap_reported_when_not_inferable() -> None:
    raw = "## Pasal 1 A\n\nIsi.\n\n## Pasal 4 B\n\nIsi.\n"
    stats = normalize_markdown(raw).stats
    assert stats.pasal_gaps == ("1->4",)
    assert stats.inferred_pasal == ()


def test_keyword_case_normalized() -> None:
    raw = "## bab iv PENUTUP\n\n## PASAL 9 Penutup\n\nIsi.\n"
    assert _headings(normalize_markdown(raw).markdown) == [
        "# BAB IV PENUTUP",
        "#### Pasal 9 Penutup",
    ]


# --- output invariants ------------------------------------------------------


@pytest.mark.parametrize("path", ALL_FIXTURES, ids=lambda p: p.name)
def test_idempotent(path: Path) -> None:
    once = normalize_markdown(path.read_text(encoding="utf-8")).markdown
    assert normalize_markdown(once).markdown == once


@pytest.mark.parametrize("path", ALL_FIXTURES, ids=lambda p: p.name)
def test_single_trailing_newline(path: Path) -> None:
    md = normalize_markdown(path.read_text(encoding="utf-8")).markdown
    assert md.endswith("\n")
    assert not md.endswith("\n\n")
    assert "\n\n\n" not in md
