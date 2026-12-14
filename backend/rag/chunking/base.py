"""Chunking contract shared by all methods (docs/RAG_PIPELINE.md § 1).

* `Chunk` — one retrievable unit; `metadata` carries the hierarchy used for citations.
* `Chunker` — protocol implemented by recursive / hierarchical / semantic chunkers.
* `HeadingMap` — heading positions of a normalized document, used to enrich chunks with
  `heading_path` / `bab` / `pasal` from their character offset (post-hoc, does not
  influence where text is split).
"""

import bisect
import hashlib
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Protocol

import tiktoken

from rag.corpus._headings import match_structural
from rag.corpus.types import CorpusDocument

NormalizedDocument = CorpusDocument

ENCODING_NAME = "cl100k_base"

_HEADING_RE = re.compile(r"^(#{1,6}) +(.+?)\s*$", re.MULTILINE)
_AYAT_RE = re.compile(r"^\((\d+[a-z]?)\)", re.MULTILINE)


@dataclass(frozen=True)
class Chunk:
    """One chunk of a document.

    Attributes:
        chunk_id: ``sha1(doc_id|method|index|text)[:16]``.
        doc_id: Source document id.
        method: ``"recursive" | "hierarchical" | "semantic"``.
        index: Position of the chunk within its document (0-based).
        text: Text that is embedded and BM25-indexed.
        metadata: ``title, category, year, source_url, heading_path, bab, pasal, ayat,
            n_tokens`` plus method-specific keys (e.g. ``start``).
    """

    chunk_id: str
    doc_id: str
    method: str
    index: int
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


class Chunker(Protocol):
    """A chunking method."""

    name: str

    def split(self, doc: NormalizedDocument) -> list[Chunk]: ...


@lru_cache(maxsize=1)
def get_encoding() -> tiktoken.Encoding:
    """Shared ``cl100k_base`` tokenizer."""
    return tiktoken.get_encoding(ENCODING_NAME)


def count_tokens(text: str) -> int:
    """Number of ``cl100k_base`` tokens in ``text`` (special tokens treated as text)."""
    return len(get_encoding().encode(text, disallowed_special=()))


def make_chunk_id(doc_id: str, method: str, index: int, text: str) -> str:
    """Deterministic chunk id."""
    raw = f"{doc_id}|{method}|{index}|{text}".encode()
    return hashlib.sha1(raw, usedforsecurity=False).hexdigest()[:16]


def first_ayat(text: str) -> str | None:
    """``"(n)"`` of the first ayat line in ``text``, if any."""
    m = _AYAT_RE.search(text)
    return f"({m.group(1)})" if m else None


@dataclass(frozen=True)
class HeadingContext:
    """Hierarchy in effect at some offset of a document."""

    heading_path: tuple[str, ...] = ()
    bab: str | None = None
    pasal: str | None = None


@dataclass(frozen=True)
class _Heading:
    offset: int
    level: int
    text: str


class HeadingMap:
    """Markdown heading positions of one document."""

    def __init__(self, markdown: str) -> None:
        self._headings = [
            _Heading(m.start(), len(m.group(1)), m.group(2)) for m in _HEADING_RE.finditer(markdown)
        ]
        self._offsets = [h.offset for h in self._headings]

    def context_at(self, offset: int) -> HeadingContext:
        """Heading context for the character at ``offset`` (headings starting at or before it)."""
        stack: list[_Heading] = []
        for h in self._headings[: bisect.bisect_right(self._offsets, offset)]:
            while stack and stack[-1].level >= h.level:
                stack.pop()
            stack.append(h)
        bab = pasal = None
        for h in stack:
            struct = match_structural(h.text)
            if struct is None:
                continue
            if struct.kind == "bab":
                bab = f"BAB {struct.num}"
            elif struct.kind == "pasal":
                pasal = f"Pasal {struct.num}"
        return HeadingContext(tuple(h.text for h in stack), bab, pasal)


def base_metadata(doc: NormalizedDocument, ctx: HeadingContext, text: str) -> dict[str, Any]:
    """Required chunk metadata (RAG_PIPELINE § 1)."""
    return {
        "title": doc.title,
        "category": doc.category,
        "year": doc.year,
        "source_url": doc.source_url,
        "heading_path": list(ctx.heading_path),
        "bab": ctx.bab,
        "pasal": ctx.pasal,
        "ayat": first_ayat(text),
        "n_tokens": count_tokens(text),
    }


def locate_pieces(markdown: str, pieces: list[str]) -> list[int]:
    """Start offset of each piece in ``markdown``, searching forward in order.

    Splitter output is contiguous: piece *i* starts after piece *i-1* starts, either
    overlaps its tail or follows it after whitespace only, and ends after it; the first
    piece starts after leading whitespace and the last one leaves only whitespace. A
    backtracking search (latest candidate first, failed ``(i, pos)`` memoized) finds an
    assignment satisfying all constraints, so repeated passages cannot misplace pieces.
    If none exists, falls back to the first occurrence ending after piece *i-1*.

    Raises:
        ValueError: If a piece is not found after the previous one at all.
    """
    if not pieces:
        return []
    n = len(markdown)
    last = len(pieces) - 1

    def skip_ws(i: int) -> int:
        while i < n and markdown[i].isspace():
            i += 1
        return i

    def candidates(k: int, prev_start: int, prev_end: int) -> list[int]:
        piece = pieces[k]
        limit = skip_ws(prev_end)
        out: list[int] = []
        pos = markdown.find(piece, prev_start + 1)
        while 0 <= pos <= limit:
            end = pos + len(piece)
            if end > prev_end and (k < last or skip_ws(end) == n):
                out.append(pos)
            pos = markdown.find(piece, pos + 1)
        out.reverse()
        return out

    failed: set[tuple[int, int]] = set()
    chosen: list[int] = []
    cands = [candidates(0, -1, 0)]
    ptrs = [0]
    while cands:
        if ptrs[-1] >= len(cands[-1]):
            cands.pop()
            ptrs.pop()
            if chosen:
                failed.add((len(chosen) - 1, chosen.pop()))
            continue
        pos = cands[-1][ptrs[-1]]
        ptrs[-1] += 1
        k = len(chosen)
        if (k, pos) in failed:
            continue
        chosen.append(pos)
        if k == last:
            return chosen
        cands.append(candidates(k + 1, pos, pos + len(pieces[k])))
        ptrs.append(0)
    return _locate_greedy(markdown, pieces)


def _locate_greedy(markdown: str, pieces: list[str]) -> list[int]:
    starts: list[int] = []
    prev_start, prev_end = -1, 0
    for piece in pieces:
        pos = markdown.find(piece, prev_start + 1)
        while pos >= 0 and pos + len(piece) <= prev_end:
            pos = markdown.find(piece, pos + 1)
        if pos < 0:
            raise ValueError(f"chunk text not found in document after offset {prev_start + 1}")
        starts.append(pos)
        prev_start, prev_end = pos, pos + len(piece)
    return starts


def merge_small_spans(
    markdown: str, spans: list[tuple[int, int]], min_tokens: int, max_tokens: int
) -> list[tuple[int, int]]:
    """Merge spans below ``min_tokens`` into the next (else previous) span if it fits.

    Spans are ``(start, end)`` offsets in source order; a merged span covers both
    originals (and the whitespace between them), so the text stays a source substring.
    """
    out = list(spans)
    i = 0
    while i < len(out):
        start, end = out[i]
        if count_tokens(markdown[start:end]) >= min_tokens or len(out) == 1:
            i += 1
            continue
        if i + 1 < len(out):
            merged = (start, max(end, out[i + 1][1]))
            if count_tokens(markdown[merged[0] : merged[1]]) <= max_tokens:
                out[i : i + 2] = [merged]
                continue
        if i > 0:
            merged = (out[i - 1][0], max(end, out[i - 1][1]))
            if count_tokens(markdown[merged[0] : merged[1]]) <= max_tokens:
                out[i - 1 : i + 1] = [merged]
                i -= 1
                continue
        i += 1
    return out


def content_offset(markdown: str, start: int) -> int:
    """First non-whitespace offset at or after ``start`` (for heading lookup)."""
    n = len(markdown)
    while start < n and markdown[start].isspace():
        start += 1
    return start
