"""Tests for upload validation helpers (no database, no models)."""

import pytest

from app.core.errors import ApiError
from app.services.ingestion import _pg_text, slugify, validate_upload

MAX = 1024


def test_validate_accepts_markdown_and_pdf() -> None:
    assert validate_upload("pedoman.md", b"# Judul\n", max_bytes=MAX) == ".md"
    assert validate_upload("SK.PDF", b"%PDF-1.7 isi", max_bytes=MAX) == ".pdf"


@pytest.mark.parametrize(
    ("filename", "content", "code"),
    [
        ("dokumen.docx", b"isi", "INVALID_FILE"),
        ("dokumen.pdf", b"bukan pdf", "INVALID_FILE"),
        ("dokumen.md", b"", "INVALID_FILE"),
    ],
)
def test_validate_rejects_bad_uploads(filename: str, content: bytes, code: str) -> None:
    with pytest.raises(ApiError) as excinfo:
        validate_upload(filename, content, max_bytes=MAX)

    assert excinfo.value.status_code == 422
    assert excinfo.value.code == code


def test_validate_rejects_oversized_file() -> None:
    with pytest.raises(ApiError) as excinfo:
        validate_upload("besar.md", b"x" * (MAX + 1), max_bytes=MAX)

    assert excinfo.value.code == "INVALID_FILE"
    assert excinfo.value.details == {"size": MAX + 1, "max_size": MAX}


def test_slugify_normalizes_titles() -> None:
    assert slugify("SK Rektor No. 12/2024") == "sk-rektor-no-12-2024"
    assert slugify("  ...  ") == "dokumen"


def test_pg_text_drops_nul_bytes() -> None:
    """PostgreSQL rejects 0x00 in text columns (one corpus PDF kept them)."""
    assert _pg_text("BAB I\x00 Ketentuan") == "BAB I Ketentuan"
    assert _pg_text("tanpa nul") == "tanpa nul"
