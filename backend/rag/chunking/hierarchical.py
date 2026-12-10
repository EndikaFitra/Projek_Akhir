"""Hierarchical chunker (docs/RAG_PIPELINE.md § 2.2).

Splits normalized markdown on headings of level 1-4 (BAB / Bagian / Paragraf / Pasal),
keeping the headings in the text (``strip_headers=False`` semantics of
`MarkdownHeaderTextSplitter`: consecutive headings without body text form one segment
with the body that follows). The split is done on character offsets instead of with
`MarkdownHeaderTextSplitter` itself because the latter rewrites whitespace, which would
break the "chunk text is a source substring" property used for offsets.

* Segments larger than the token budget are sub-split recursively (overlap 64) and
  inherit the parent metadata.
* Segments below ``min_chunk_tokens`` are merged into the next segment of the same BAB,
  unless that would put two different Pasal in one chunk.
* The embedded text is prefixed by a contextual header ``"{title} > {bab} > {pasal}"``;
  the budget for the body is reduced by the header's tokens so the total stays ≤ 512.
"""

import itertools
import re
from dataclasses import dataclass
from typing import Any

from rag.chunking.base import (
    Chunk,
    HeadingContext,
    HeadingMap,
    NormalizedDocument,
    count_tokens,
    first_ayat,
    locate_pieces,
    make_chunk_id,
)
from rag.chunking.recursive import split_text_bounded
from rag.config import RAGConfig
from rag.corpus._headings import match_structural

_SPLIT_HEADING_RE = re.compile(r"^#{1,4} +\S.*$", re.MULTILINE)
_JOIN_MARGIN = 2


@dataclass(frozen=True)
class _Unit:
    start: int
    end: int
    ctx: HeadingContext


def _has_body(text: str) -> bool:
    """True if ``text`` has a non-blank line that is not a split heading."""
    return any(line.strip() and not _SPLIT_HEADING_RE.match(line) for line in text.splitlines())


def header_segments(markdown: str) -> list[tuple[int, int]]:
    """``(start, end)`` spans split before level 1-4 headings.

    A heading starts a new segment if the current segment already has body text or
    already contains a heading of the same or deeper level (so heading-only Pasal such
    as ``#### Pasal 5 Cukup jelas`` stay separate); a deeper heading directly under its
    parent heading joins the parent's segment.
    """
    bounds = [0]
    deepest = 0
    for m in _SPLIT_HEADING_RE.finditer(markdown):
        level = len(m.group(0)) - len(m.group(0).lstrip("#"))
        if m.start() > bounds[-1] and (
            _has_body(markdown[bounds[-1] : m.start()]) or level <= deepest
        ):
            bounds.append(m.start())
            deepest = 0
        deepest = max(deepest, level)
    bounds.append(len(markdown))
    return [(s, e) for s, e in itertools.pairwise(bounds) if markdown[s:e].strip()]


def _structural_headings(ctx: HeadingContext) -> list[str]:
    out = []
    for heading in ctx.heading_path:
        struct = match_structural(heading)
        if struct is not None and struct.kind in ("bab", "pasal"):
            out.append(heading)
    return out


def context_header(title: str, ctx: HeadingContext) -> str:
    """``"{title} > {bab} > {pasal}"``; non-regulation text uses its nearest heading."""
    parts = _structural_headings(ctx) or list(ctx.heading_path[-1:])
    return " > ".join([title, *parts])


def _trim(markdown: str, start: int, end: int) -> tuple[int, int]:
    while start < end and markdown[start].isspace():
        start += 1
    while end > start and markdown[end - 1].isspace():
        end -= 1
    return start, end


class HierarchicalChunker:
    """`Chunker` implementation for the ``hierarchical`` method."""

    name = "hierarchical"

    def __init__(self, config: RAGConfig | None = None) -> None:
        cfg = config or RAGConfig()
        self.chunk_size = cfg.chunk_size
        self.chunk_overlap = cfg.chunk_overlap
        self.min_chunk_tokens = cfg.min_chunk_tokens

    def _header(self, title: str, ctx: HeadingContext) -> str:
        """Contextual header, compacted to labels (``BAB V > Pasal 13``) when it would
        take more than a quarter of the token budget."""
        limit = self.chunk_size // 4
        full = context_header(title, ctx)
        if count_tokens(full) <= limit:
            return full
        labels = [x for x in (ctx.bab, ctx.pasal) if x]
        for candidate in (" > ".join([title, *labels]), " > ".join(labels)):
            if candidate and count_tokens(candidate) <= limit:
                return candidate
        return ""

    def _budget(self, title: str, ctx: HeadingContext) -> int:
        header = self._header(title, ctx)
        header_tokens = count_tokens(header + "\n") if header else 0
        # Small margin: token counts are not strictly additive across the join.
        return max(1, self.chunk_size - header_tokens - _JOIN_MARGIN)

    def _units(self, doc: NormalizedDocument) -> list[_Unit]:
        markdown = doc.markdown
        headings = HeadingMap(markdown)
        units: list[_Unit] = []
        for seg_start, seg_end in header_segments(markdown):
            start, end = _trim(markdown, seg_start, seg_end)
            body = markdown[start:end]
            # Context = headings in effect at the last line of the segment's heading block.
            last_heading = max((m.start() for m in _SPLIT_HEADING_RE.finditer(body)), default=None)
            ctx = headings.context_at(start + last_heading if last_heading is not None else start)
            budget = self._budget(doc.title, ctx)
            if count_tokens(body) <= budget:
                units.append(_Unit(start, end, ctx))
                continue
            pieces = split_text_bounded(body, budget, min(self.chunk_overlap, budget // 4))
            for offset, piece in zip(locate_pieces(body, pieces), pieces, strict=True):
                units.append(_Unit(start + offset, start + offset + len(piece), ctx))
        return units

    def _mergeable(self, a: _Unit, b: _Unit) -> bool:
        if a.ctx.bab != b.ctx.bab:
            return False
        return a.ctx.pasal is None or b.ctx.pasal is None or a.ctx.pasal == b.ctx.pasal

    def _merge_small(self, doc: NormalizedDocument, units: list[_Unit]) -> list[_Unit]:
        markdown = doc.markdown
        out = list(units)
        i = 0
        while i + 1 < len(out):
            a, b = out[i], out[i + 1]
            if count_tokens(markdown[a.start : a.end]) >= self.min_chunk_tokens or not (
                self._mergeable(a, b)
            ):
                i += 1
                continue
            ctx = b.ctx if b.ctx.pasal is not None or a.ctx.pasal is None else a.ctx
            merged = _Unit(a.start, max(a.end, b.end), ctx)
            if count_tokens(markdown[merged.start : merged.end]) <= self._budget(doc.title, ctx):
                out[i : i + 2] = [merged]
            else:
                i += 1
        return out

    def split(self, doc: NormalizedDocument) -> list[Chunk]:
        markdown = doc.markdown
        units = self._merge_small(doc, self._units(doc))
        chunks: list[Chunk] = []
        for index, unit in enumerate(units):
            body = markdown[unit.start : unit.end]
            header = self._header(doc.title, unit.ctx)
            text = f"{header}\n{body}" if header else body
            heading_path = list(unit.ctx.heading_path) or [doc.title]
            metadata: dict[str, Any] = {
                "title": doc.title,
                "category": doc.category,
                "year": doc.year,
                "source_url": doc.source_url,
                "heading_path": heading_path,
                "bab": unit.ctx.bab,
                "pasal": unit.ctx.pasal,
                "ayat": first_ayat(body),
                "n_tokens": count_tokens(text),
                "start": unit.start,
                "end": unit.end,
            }
            chunks.append(
                Chunk(
                    chunk_id=make_chunk_id(doc.doc_id, self.name, index, text),
                    doc_id=doc.doc_id,
                    method=self.name,
                    index=index,
                    text=text,
                    metadata=metadata,
                )
            )
        return chunks
