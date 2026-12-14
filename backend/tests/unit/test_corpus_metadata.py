"""Tests for `rag.corpus.metadata`."""

import json
from pathlib import Path

import pytest

from rag.corpus.metadata import (
    DocIdCollisionError,
    assign_doc_ids,
    choose_title,
    extract_year,
    load_category_index,
    load_manifest_index,
    slugify,
)


@pytest.mark.parametrize(
    ("stem", "expected"),
    [
        ("peraturan-akademik-2024", "peraturan-akademik-2024"),
        ("peraturan-direktur_tentang-x", "peraturan-direktur-tentang-x"),
        ("0125_Sertifikat  LAM__Teknik", "0125-sertifikat-lam-teknik"),
        ("-_Judul (Final)_-", "judul-final"),
        ("a---b", "a-b"),
    ],
)
def test_slugify(stem: str, expected: str) -> None:
    assert slugify(stem) == expected


def test_slugify_empty_raises() -> None:
    with pytest.raises(ValueError):
        slugify("___")


def test_assign_doc_ids_collision() -> None:
    assert assign_doc_ids(["a_b", "c"]) == {"a_b": "a-b", "c": "c"}
    with pytest.raises(DocIdCollisionError):
        assign_doc_ids(["a_b", "a-b"])


@pytest.mark.parametrize(
    ("candidates", "expected"),
    [
        (("peraturan-akademik-2024", None), 2024),
        (("sk_2018_final", "x"), 2018),
        (("sk 1996 ekstensi", None), 1996),
        (("nomor-12345-x", "Peraturan Tahun 2023"), 2023),  # 12345 is not a year
        (("sk-1900-old-2040", "judul 2041"), None),  # out of range
        (("form-a1999b", None), None),  # not separated
        (("tanpa-tahun", "Judul Tanpa Tahun"), None),
        (("dok-2019-rev-2020", None), 2019),  # first match wins
        (("dok", "Statuta (2025)"), 2025),
    ],
)
def test_extract_year(candidates: tuple[str | None, ...], expected: int | None) -> None:
    assert extract_year(*candidates) == expected


def test_choose_title_fallback_chain() -> None:
    assert choose_title("Judul  Manifest", "Heading", "stem") == "Judul Manifest"
    assert choose_title(None, "Heading Pertama", "stem") == "Heading Pertama"
    assert choose_title("  ", None, "stem") == "stem"


def test_manifest_index_by_stem(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.json"
    entries = [
        {
            "title": "Statuta",
            "download_url": "https://x/statuta.pdf",
            "relative_path": "Statuta/statuta-pens_2.pdf",
        },
        {
            "title": "Dup",
            "download_url": "https://x/dup.pdf",
            "relative_path": "Z/statuta-pens_2.pdf",
        },
        {"title": "No path"},
    ]
    manifest.write_text(json.dumps(entries), encoding="utf-8")

    index = load_manifest_index(manifest)

    assert set(index) == {"statuta-pens_2"}
    assert index["statuta-pens_2"].title == "Statuta"
    assert index["statuta-pens_2"].download_url == "https://x/statuta.pdf"


def test_manifest_must_be_list(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        load_manifest_index(manifest)


def test_category_index_recursive_and_ambiguous(tmp_path: Path) -> None:
    root = tmp_path / "by_type"
    (root / "05_SK" / "Akreditasi").mkdir(parents=True)
    (root / "02_Statuta").mkdir(parents=True)
    (root / "05_SK" / "Akreditasi" / "sk-a.pdf").write_bytes(b"")
    (root / "02_Statuta" / "statuta.pdf").write_bytes(b"")
    (root / "05_SK" / "statuta.docx").write_bytes(b"")

    index = load_category_index(root)

    assert index.by_stem == {"sk-a": "05_SK", "statuta": "02_Statuta"}
    assert len(index.warnings) == 1
    assert "statuta" in index.warnings[0]


def test_category_index_missing_dir(tmp_path: Path) -> None:
    index = load_category_index(tmp_path / "missing")
    assert index.by_stem == {}
    assert index.warnings
