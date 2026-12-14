"""Tests for the Indonesian-aware sentence splitter (TASK-05)."""

import pytest

from rag.chunking.sentences import split_sentences


def _texts(text: str) -> list[str]:
    return [text[s:e] for s, e in split_sentences(text)]


def _assert_covers(text: str) -> None:
    spans = split_sentences(text)
    covered = [False] * len(text)
    prev_end = 0
    for s, e in spans:
        assert s >= prev_end
        assert s < e
        assert text[s:e] == text[s:e].strip()
        for i in range(s, e):
            covered[i] = True
        prev_end = e
    assert all(covered[i] for i, ch in enumerate(text) if not ch.isspace())


def test_pasal_ayat_reference_kept_intact() -> None:
    text = "Mahasiswa wajib mengikuti Pasal 5 ayat (2) dan seterusnya. Dosen hadir."
    out = _texts(text)
    assert len(out) == 2
    assert "Pasal 5 ayat (2)" in out[0]
    assert out[1] == "Dosen hadir."


def test_dll_is_not_a_boundary() -> None:
    out = _texts("Buku, alat tulis, dll. harus dibawa. Selesai.")
    assert out == ["Buku, alat tulis, dll. harus dibawa.", "Selesai."]


def test_nomor_abbreviation() -> None:
    assert _texts("No. 12 Tahun 2012 berlaku.") == ["No. 12 Tahun 2012 berlaku."]


def test_ayat_lines_are_sentences() -> None:
    text = "(1) Mahasiswa wajib hadir\n(2) Dosen wajib mengajar"
    assert _texts(text) == ["(1) Mahasiswa wajib hadir", "(2) Dosen wajib mengajar"]


def test_letter_list_lines_are_sentences() -> None:
    assert _texts("a. satu\nb. dua") == ["a. satu", "b. dua"]


@pytest.mark.parametrize(
    "text",
    [
        "Lihat dst. sampai akhir.",
        "Dipimpin oleh Prof. Budi.",
        "Ditandatangani Dr. Ir. Ani, S.T., M.T. pada hari ini.",
        "Berlaku s.d. akhir semester.",
        "Nilai minimal 2.75 untuk lulus.",
        "Ketentuan pada bagian IV. berlaku umum.",
        "Diatur dalam angka 12. dan seterusnya.",
    ],
)
def test_abbreviations_and_enumerators_do_not_split(text: str) -> None:
    assert _texts(text) == [text]


def test_question_exclamation_and_closing_quote() -> None:
    out = _texts('Apakah wajib? Ya! Ia berkata "selesai." Lalu pergi.')
    assert out == ["Apakah wajib?", "Ya!", 'Ia berkata "selesai."', "Lalu pergi."]


def test_closing_parenthesis_after_period() -> None:
    out = _texts("Lihat lampiran (berlaku umum.) Kemudian dilanjutkan.")
    assert out == ["Lihat lampiran (berlaku umum.)", "Kemudian dilanjutkan."]


def test_headings_and_bullets_are_own_sentences() -> None:
    text = "# BAB I UMUM\n\n#### Pasal 1 Arti\n\n- butir pertama\n- butir kedua. Lanjut.\n"
    assert _texts(text) == [
        "# BAB I UMUM",
        "#### Pasal 1 Arti",
        "- butir pertama",
        "- butir kedua.",
        "Lanjut.",
    ]


def test_url_like_token_not_treated_as_title() -> None:
    out = _texts("Kunjungi pens.ac.id. Terima kasih.")
    assert out == ["Kunjungi pens.ac.id.", "Terima kasih."]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   \n\n  ",
        "Satu. Dua.  Tiga.\n\n\n  (1) empat  \n a. lima. b. enam",
        "Kalimat tanpa titik\n  \tBaris kedua.   ",
        "# Judul\n\nMahasiswa wajib mengikuti Pasal 5 ayat (2) dst. Dosen hadir! Ok?\n",
    ],
)
def test_spans_cover_all_non_whitespace(text: str) -> None:
    _assert_covers(text)


def test_empty_text() -> None:
    assert split_sentences("") == []
    assert split_sentences(" \n\t ") == []
