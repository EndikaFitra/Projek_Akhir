"""Tests for `rag.corpus.dedup`."""

import pytest

from rag.corpus.dedup import exact_key, find_duplicates, jaccard, shingles


def _words(n: int, prefix: str = "w") -> list[str]:
    return [f"{prefix}{i}" for i in range(n)]


def test_exact_key_ignores_case_and_whitespace() -> None:
    assert exact_key("Pasal  1\n\nIsi") == exact_key("pasal 1 isi")
    assert exact_key("pasal 1") != exact_key("pasal 2")


def test_shingles_and_jaccard() -> None:
    assert shingles("a b c") == frozenset({"a b c"})
    assert len(shingles(" ".join(_words(10)))) == 6
    assert shingles("") == frozenset()
    a = frozenset({"x", "y"})
    assert jaccard(a, a) == 1.0
    assert jaccard(a, frozenset({"y", "z"})) == pytest.approx(1 / 3)
    assert jaccard(frozenset(), frozenset()) == 0.0


def test_exact_duplicate_canonical_longest() -> None:
    base = " ".join(_words(50))
    texts = {
        "b-short": base,
        "a-long": base.upper() + "\n\n",  # same normalized key but longer raw text
        "other": " ".join(_words(50, "z")),
    }
    result = find_duplicates(texts)

    assert result.duplicate_of == {"b-short": "a-long"}
    assert len(result.clusters) == 1
    assert result.clusters[0].canonical == "a-long"
    assert result.clusters[0].members == ("a-long", "b-short")
    assert [(p.doc_a, p.doc_b, p.kind, p.score) for p in result.pairs] == [
        ("a-long", "b-short", "exact", 1.0)
    ]


def test_exact_tie_breaks_on_smallest_doc_id() -> None:
    text = " ".join(_words(20))
    result = find_duplicates({"z": text, "m": text, "a": text})
    assert result.duplicate_of == {"m": "a", "z": "a"}


def test_near_duplicate_at_or_above_threshold() -> None:
    words = _words(300)
    near = [*words[:-1], "changed"]  # 296 shared shingles out of 297 + 1 → J ≈ 0.993
    result = find_duplicates({"doc-a": " ".join(words), "doc-b": " ".join(near)})

    assert len(result.pairs) == 1
    pair = result.pairs[0]
    assert pair.kind == "near"
    assert pair.score >= 0.9
    assert set(result.duplicate_of) == {"doc-b"} or set(result.duplicate_of) == {"doc-a"}


def test_below_threshold_not_duplicate() -> None:
    words = _words(100)
    # Change every 10th word → most 5-gram shingles differ.
    changed = [f"x{i}" if i % 10 == 0 else w for i, w in enumerate(words)]
    result = find_duplicates({"a": " ".join(words), "b": " ".join(changed)})
    assert result.duplicate_of == {}
    assert result.pairs == []
    assert result.clusters == []


def test_size_ratio_prune_skips_impossible_pairs() -> None:
    words = _words(100)
    result = find_duplicates({"short": " ".join(words[:50]), "long": " ".join(words)})
    assert result.pairs == []


def test_transitive_cluster_single_canonical() -> None:
    base = _words(400)
    t1 = " ".join(base)
    t2 = " ".join([*base, "extra"])
    t3 = " ".join([*base, "extra", "more"])
    result = find_duplicates({"c1": t1, "c2": t2, "c3": t3})
    assert len(result.clusters) == 1
    assert result.clusters[0].canonical == "c3"
    assert result.duplicate_of == {"c1": "c3", "c2": "c3"}


def test_default_threshold_rejects_template_siblings() -> None:
    # 100 words, last 3 differ -> 93 shared of 96+3 shingles: J ~ 0.94 (< 0.96).
    words = _words(100)
    sibling = [*words[:-3], "p", "q", "r"]
    result = find_duplicates({"a": " ".join(words), "b": " ".join(sibling)})
    assert result.duplicate_of == {}
    assert find_duplicates(
        {"a": " ".join(words), "b": " ".join(sibling)}, threshold=0.9
    ).duplicate_of


def test_different_years_never_duplicates() -> None:
    text = " ".join(_words(50))
    result = find_duplicates(
        {"perak-2022": text, "perak-2023": text, "perak-2023-copy": text},
        years={"perak-2022": 2022, "perak-2023": 2023, "perak-2023-copy": 2023},
    )
    assert result.duplicate_of == {"perak-2023-copy": "perak-2023"}


def test_unknown_year_does_not_block_duplicates() -> None:
    text = " ".join(_words(50))
    result = find_duplicates({"a": text, "b": text}, years={"a": 2020, "b": None})
    assert result.duplicate_of == {"b": "a"}


def test_empty_texts_are_not_near_duplicates() -> None:
    result = find_duplicates({"a": "", "b": "!!!"})
    # Both have empty shingle sets but different exact keys.
    assert result.duplicate_of == {}
