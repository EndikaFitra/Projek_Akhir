"""Slow integration test: parse a real PDF with the MinerU Cloud API (v4)."""

import os
from pathlib import Path

import pytest

from rag.env import load_env
from rag.parsing.mineru import parse_pdf_normalized

load_env()

PDF_ROOT = Path(__file__).resolve().parents[3] / "data" / "documents_by_type"

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(not os.environ.get("MINERU_API_KEY"), reason="MINERU_API_KEY belum di-set"),
]


def _pick_pdf() -> Path:
    pdfs = sorted(PDF_ROOT.rglob("*.pdf"))
    if not pdfs:
        pytest.skip(f"Tidak ada PDF di {PDF_ROOT}")
    for pdf in pdfs:
        if "peraturan" in pdf.name.lower():
            return pdf
    return pdfs[0]


async def test_parse_real_pdf_returns_markdown() -> None:
    pdf = _pick_pdf()
    normalized = await parse_pdf_normalized(pdf, timeout_s=600)
    assert normalized.markdown.strip()
