"""Normalization checks on the real corpus in data/documents (TASK-02 AC)."""

from pathlib import Path

import pytest

from rag.corpus.normalizer import normalize_markdown
from rag.corpus.types import NormalizedText

DOCS = Path(__file__).resolve().parents[3] / "data" / "documents"

pytestmark = pytest.mark.skipif(not DOCS.is_dir(), reason="data/documents not available")


def _norm(stem: str) -> NormalizedText:
    return normalize_markdown((DOCS / f"{stem}.md").read_text(encoding="utf-8", errors="replace"))


def _contiguous(numbers: tuple[str, ...]) -> bool:
    return list(numbers) == [str(i) for i in range(1, len(numbers) + 1)]


def test_peraturan_akademik_2024() -> None:
    result = _norm("peraturan-akademik-2024")
    stats = result.stats
    assert _contiguous(stats.pasal_numbers)
    assert stats.pasal_gaps == ()
    assert stats.inferred_pasal == ("17",)
    heads = {line for line in result.markdown.splitlines() if line.startswith("#")}
    assert "#### Pasal 7 Pemenuhan Beban Belajar" in heads
    assert "#### Pasal 2 Penyelenggaraan Program Pendidikan" in heads
    assert "#### Pasal 35 Pencabutan Status Kemahasiswaan" in heads


@pytest.mark.parametrize(
    ("stem", "n_pasal"),
    [
        ("statuta-pens-2", 94),
        ("peraturan-akademik-2023", 38),
        ("permendiktisaintek-tentang-statuta-pens", 76),
    ],
)
def test_core_regulations_contiguous(stem: str, n_pasal: int) -> None:
    stats = _norm(stem).stats
    assert len(stats.pasal_numbers) == n_pasal
    assert _contiguous(stats.pasal_numbers)
    assert stats.inferred_pasal == ()


def test_peraturan_akademik_2018_known_source_gap() -> None:
    # Pasal 35 is absent from the parsed source and not inferable (PRD D6) -> reported, not guessed.
    stats = _norm("peraturan-akademik-2018-2").stats
    assert stats.inferred_pasal == ("15",)
    assert stats.pasal_gaps == ("34->36",)


def test_whole_corpus_normalizes_and_is_idempotent() -> None:
    files = sorted(DOCS.glob("*.md"))
    assert len(files) == 303
    for path in files:
        once = normalize_markdown(path.read_text(encoding="utf-8", errors="replace")).markdown
        assert normalize_markdown(once).markdown == once, path.name
