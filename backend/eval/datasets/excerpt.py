"""Extract verbatim excerpts from the normalized corpus.

Ground-truth contexts in the test set must be document text, not chunk ids
(`docs/EVALUATION.md` § 3). This module splits regulation documents on their
`Pasal` headings, other documents on markdown headings, and keeps markdown table
blocks intact.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_PASAL = re.compile(r"^#{1,6}\s*Pasal\s+(\d+)\b(.*)$", re.IGNORECASE)
_TABLE_ROW = re.compile(r"^\s*\|")
_TABLE_SEPARATOR = re.compile(r"^\s*\|?[\s:|-]+\|[\s:|-]*$")

MIN_SECTION_CHARS = 180
MAX_SECTION_CHARS = 3000
MAX_TABLE_CHARS = 6000

# docs/EVALUATION.md § 3 priority order: peraturan akademik, statuta, layanan
# kemahasiswaan, kode etik, pedoman, kalender akademik.
PRIORITY_DOC_IDS: tuple[str, ...] = (
    "peraturan-akademik-2024",
    "peraturan-akademik-2023",
    "peraturan-akademik-2018-2",
    "statuta-pens-2",
    "peraturan-direktur-tentang-layanan-kemahasiswaan",
    "2-kode-etik-mahasiswa-8-fix",
    "1-kode-etik-pens-4-fix",
    "3-kode-etik-dosen-pens-6-fix",
    "pedoman-pelaksanaan-skem-reguler",
    "pedoman-pelaksanaan-skem-pjj",
    "gelar-akademik-2025",
    "gelar-ijazah",
    "gelar-lulusan-dalam-bahasa-inggris",
    "nomor-17-tahun-2025-otk-pens",
    "sk-pedoman-bantuan-kompetisi-mahasiswa-pens",
)

TABLE_PRIORITY_DOC_IDS: tuple[str, ...] = (
    "gelar-akademik-2025",
    "kalender-akademik-tahun-2018-2019",
    "sk-kalender-akademik-tahun-2024-2025",
    "peraturan-akademik-2023",
    "peraturan-akademik-2018-2",
    "pedoman-pelaksanaan-skem-reguler",
    "pedoman-pelaksanaan-skem-pjj",
    "perak-pens-2022",
    "panduan-wisuda-ke-16",
    "formulir-pendaftaran-persetujuan-dan-konversi-mbkm",
)

ExcerptKind = Literal["pasal", "section", "table"]


@dataclass(frozen=True)
class CorpusDoc:
    """One normalized corpus document (`artifacts/corpus/documents.jsonl`)."""

    doc_id: str
    title: str
    category: str
    is_regulation: bool
    markdown: str
    year: int | None


@dataclass(frozen=True)
class Excerpt:
    """A verbatim slice of a document used as ground-truth context."""

    doc_id: str
    title: str
    category: str
    label: str
    text: str
    kind: ExcerptKind

    @property
    def key(self) -> str:
        """Stable identifier used for deduplication and planning."""
        return f"{self.doc_id}:{self.label}"


def _as_text(value: Any) -> str:
    return "" if value is None else str(value)


def load_corpus_documents(path: Path) -> list[CorpusDoc]:
    """Load deduplicated documents from the JSONL produced by `rag.cli normalize`."""
    documents: list[CorpusDoc] = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            raw: dict[str, Any] = json.loads(line)
            if raw.get("duplicate_of"):
                continue
            markdown = _as_text(raw.get("markdown"))
            if not markdown.strip():
                continue
            year = raw.get("year")
            documents.append(
                CorpusDoc(
                    doc_id=_as_text(raw.get("doc_id")),
                    title=_as_text(raw.get("title")) or _as_text(raw.get("doc_id")),
                    category=_as_text(raw.get("category")),
                    is_regulation=bool(raw.get("is_regulation")),
                    markdown=markdown,
                    year=year if isinstance(year, int) else None,
                )
            )
    return documents


def priority_rank(doc_id: str, order: tuple[str, ...] = PRIORITY_DOC_IDS) -> int:
    """Return the position of `doc_id` in a priority list (last for unknown docs)."""
    try:
        return order.index(doc_id)
    except ValueError:
        return len(order)


def _clean(text: str) -> str:
    """Collapse trailing spaces and runs of blank lines without touching content."""
    lines = [line.rstrip() for line in text.splitlines()]
    cleaned: list[str] = []
    blank = 0
    for line in lines:
        if line:
            blank = 0
            cleaned.append(line)
            continue
        blank += 1
        if blank <= 1:
            cleaned.append("")
    return "\n".join(cleaned).strip()


def _pasal_sections(markdown: str) -> list[tuple[str, str]]:
    """Split a regulation document into `(label, text)` blocks per Pasal."""
    sections: list[tuple[str, str]] = []
    label: str | None = None
    buffer: list[str] = []
    for line in markdown.splitlines():
        match = _PASAL.match(line)
        if match:
            if label is not None and buffer:
                sections.append((label, "\n".join(buffer).strip()))
            subtitle = match.group(2).strip()
            label = f"Pasal {match.group(1)}" + (f" {subtitle}" if subtitle else "")
            buffer = [line]
            continue
        if label is not None and _HEADING.match(line):
            if buffer:
                sections.append((label, "\n".join(buffer).strip()))
            label, buffer = None, []
            continue
        if label is not None:
            buffer.append(line)
    if label is not None and buffer:
        sections.append((label, "\n".join(buffer).strip()))
    return sections


def _heading_sections(markdown: str) -> list[tuple[str, str]]:
    """Split a non-regulation document into `(heading, text)` blocks."""
    sections: list[tuple[str, str]] = []
    label: str | None = None
    buffer: list[str] = []
    for line in markdown.splitlines():
        match = _HEADING.match(line)
        if match:
            if label is not None and buffer:
                sections.append((label, "\n".join(buffer).strip()))
            label = match.group(2).strip()
            buffer = [line]
            continue
        if label is not None:
            buffer.append(line)
    if label is not None and buffer:
        sections.append((label, "\n".join(buffer).strip()))
    return sections


def _nearest_heading(lines: list[str], start: int, lookback: int = 8) -> str:
    for index in range(start - 1, max(start - lookback, 0) - 1, -1):
        match = _HEADING.match(lines[index])
        if match:
            return match.group(2).strip()
    return ""


def _table_blocks(markdown: str) -> list[tuple[str, str]]:
    """Return `(label, text)` for every markdown table with a separator row."""
    lines = markdown.splitlines()
    blocks: list[tuple[int, int]] = []
    start: int | None = None
    for index, line in enumerate(lines):
        if _TABLE_ROW.match(line):
            if start is None:
                start = index
        elif start is not None:
            blocks.append((start, index))
            start = None
    if start is not None:
        blocks.append((start, len(lines)))

    tables: list[tuple[str, str]] = []
    for start, end in blocks:
        block = lines[start:end]
        if len(block) < 3:
            continue
        if not any(_TABLE_SEPARATOR.match(line) for line in block[:2]):
            continue
        heading = _nearest_heading(lines, start)
        caption = [line for line in lines[max(start - 2, 0) : start] if line.strip()]
        text = _clean("\n".join([heading, *caption, *block]))
        if not text:
            continue
        label = f"Tabel: {heading}" if heading else "Tabel"
        tables.append((label, text[:MAX_TABLE_CHARS]))
    return tables


def extract_excerpts(doc: CorpusDoc) -> list[Excerpt]:
    """Extract Pasal/section and table excerpts from one document."""
    excerpts: list[Excerpt] = []
    raw_sections = _pasal_sections(doc.markdown) if doc.is_regulation else []
    if not raw_sections:
        raw_sections = _heading_sections(doc.markdown)
    for label, raw in raw_sections:
        text = _clean(raw)
        if not MIN_SECTION_CHARS <= len(text) <= MAX_SECTION_CHARS:
            continue
        kind: ExcerptKind = (
            "pasal" if doc.is_regulation and label.startswith("Pasal ") else "section"
        )
        excerpts.append(
            Excerpt(
                doc_id=doc.doc_id,
                title=doc.title,
                category=doc.category,
                label=label,
                text=text,
                kind=kind,
            )
        )
    for label, text in _table_blocks(doc.markdown):
        if len(text) < MIN_SECTION_CHARS:
            continue
        excerpts.append(
            Excerpt(
                doc_id=doc.doc_id,
                title=doc.title,
                category=doc.category,
                label=label,
                text=text,
                kind="table",
            )
        )
    return excerpts
