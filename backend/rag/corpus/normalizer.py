"""Markdown normalization for the corpus (TASK-02, docs/DATA_CORPUS.md § 3, PRD D6)."""

import itertools
import re
from dataclasses import dataclass

from rag.corpus._clean import clean_text
from rag.corpus._headings import (
    Structural,
    match_structural,
    pasal_int,
    split_embedded_pasal,
    strip_markup,
)
from rag.corpus.types import NormalizationStats, NormalizedText

_HEADING_RE = re.compile(r"^(#{1,6})\s*(.*)$")
_AYAT_RE = re.compile(r"^\((\d+)\)")
_ENUM_RE = re.compile(r"^(?:\(\w{1,3}\)|\w{1,3}[.)])\s")
_PREAMBLE = "Pembukaan"
_MAX_TITLE_CHARS = 120
_MAX_TITLE_WORDS = 15


@dataclass
class _Node:
    kind: str  # "blank" | "heading" | "para"
    text: str
    level: int = 0
    struct: Structural | None = None
    inferred: bool = False


def _parse(text: str) -> list[_Node]:
    nodes: list[_Node] = []
    for line in text.split("\n"):
        if not line.strip():
            nodes.append(_Node("blank", ""))
            continue
        m = _HEADING_RE.match(line)
        if m:
            nodes.append(_Node("heading", strip_markup(m.group(2)), len(m.group(1))))
        else:
            nodes.append(_Node("para", line))
    return nodes


def _detect(nodes: list[_Node]) -> list[_Node]:
    """Mark structural headings; recover plain `Pasal N` lines and embedded Pasal (D6 a/b)."""
    out: list[_Node] = []
    last = 0
    for node in nodes:
        if node.kind == "blank" or not node.text:
            out.append(node if node.kind == "blank" else _Node("blank", ""))
            continue
        if node.kind == "heading":
            split = split_embedded_pasal(node.text, last + 1)
            if split:
                prefix, pasal = split
                head = match_structural(prefix)
                if head and head.kind == "bab":
                    out.append(_Node("heading", prefix, struct=head))
                else:
                    out.append(_Node("para", prefix))
                out.append(_Node("heading", node.text, struct=pasal))
                last += 1
                continue
            struct = match_structural(node.text)
            node.struct = struct
        else:
            struct = match_structural(node.text)
            # A plain line is a Pasal heading only if it is exactly `Pasal N` and moves forward.
            num = pasal_int(struct.num) if struct and struct.kind == "pasal" else None
            if struct and not struct.title and num is not None and num > last:
                node = _Node("heading", node.text, struct=struct)
            else:
                struct = None
        if struct and struct.kind == "pasal":
            num = pasal_int(struct.num)
            if num is not None:
                last = num
        out.append(node)
    return out


def _title_like(text: str) -> bool:
    return (
        0 < len(text) <= _MAX_TITLE_CHARS
        and len(text.split()) <= _MAX_TITLE_WORDS
        and not text.endswith((":", ".", ";", ","))
        and not _ENUM_RE.match(text)
        and text[0].isupper()
        and match_structural(text) is None
    )


def _merge_titles(nodes: list[_Node]) -> list[_Node]:
    """Merge a title-less BAB/Pasal with the following title-like heading or line."""
    out: list[_Node] = []
    i = 0
    while i < len(nodes):
        node = nodes[i]
        out.append(node)
        i += 1
        if not (node.struct and not node.struct.title):
            continue
        j = i
        while j < len(nodes) and nodes[j].kind == "blank":
            j += 1
        if j < len(nodes) and nodes[j].struct is None and _title_like(nodes[j].text):
            s = node.struct
            node.struct = Structural(s.kind, s.num, nodes[j].text)
            i = j + 1
    return out


def _infer_missing(nodes: list[_Node]) -> list[_Node]:
    """D6 (c): insert a single missing Pasal at the unique ayat restart of the previous Pasal."""
    idx = [
        i
        for i, n in enumerate(nodes)
        if n.struct and n.struct.kind == "pasal" and pasal_int(n.struct.num) is not None
    ]
    inserts: list[tuple[int, int]] = []
    for a, b in itertools.pairwise(idx):
        na = pasal_int(nodes[a].struct.num)  # type: ignore[union-attr]
        nb = pasal_int(nodes[b].struct.num)  # type: ignore[union-attr]
        if na is None or nb is None or nb - na != 2:
            continue
        restarts: list[int] = []
        prev_ayat = 0
        for k in range(a + 1, b):
            if nodes[k].struct is not None:
                break
            m = _AYAT_RE.match(nodes[k].text) if nodes[k].kind == "para" else None
            if not m:
                continue
            ayat = int(m.group(1))
            if ayat == 1 and prev_ayat >= 2:
                restarts.append(k)
            prev_ayat = ayat
        if len(restarts) == 1:
            inserts.append((restarts[0], na + 1))
    for pos, num in sorted(inserts, reverse=True):
        pasal = Structural("pasal", str(num), "")
        nodes[pos:pos] = [
            _Node("heading", f"Pasal {num}", struct=pasal, inferred=True),
            _Node("blank", ""),
        ]
    return nodes


def _gaps(numbers: list[str]) -> list[str]:
    gaps: list[str] = []
    prev: int | None = None
    for raw in numbers:
        cur = pasal_int(raw)
        if cur is None:
            continue
        if prev is not None and cur > prev + 1:
            gaps.append(f"{prev}->{cur}")
        prev = cur
    return gaps


def _emit(lines: list[str], text: str, heading: bool) -> None:
    if heading:
        lines.extend(["", text, ""])
    else:
        lines.append(text)


def _finish(lines: list[str]) -> str:
    out: list[str] = []
    for line in lines:
        if not line and (not out or not out[-1]):
            continue
        out.append(line)
    return "\n".join(out).strip("\n") + "\n"


def _render_regulation(nodes: list[_Node]) -> tuple[str, NormalizationStats]:
    first = next(i for i, n in enumerate(nodes) if n.struct is not None)
    lines: list[str] = []
    demoted = 0
    preamble = [n for n in nodes[:first] if n.kind != "blank"]
    if preamble and preamble[0].kind == "heading" and preamble[0].text == _PREAMBLE:
        preamble = preamble[1:]
    if preamble:
        _emit(lines, f"# {_PREAMBLE}", heading=True)
        for n in preamble:
            demoted += n.kind == "heading"
            lines.extend([n.text, ""])
    bab = 0
    numbers: list[str] = []
    inferred: list[str] = []
    for n in nodes[first:]:
        if n.kind == "blank":
            lines.append("")
        elif n.struct is not None:
            _emit(lines, n.struct.render(), heading=True)
            bab += n.struct.kind == "bab"
            if n.struct.kind == "pasal":
                numbers.append(n.struct.num)
                if n.inferred:
                    inferred.append(n.struct.num)
        elif n.kind == "heading":
            demoted += 1
            lines.extend(["", n.text, ""])
        else:
            lines.append(n.text)
    stats = NormalizationStats(
        bab_count=bab,
        pasal_numbers=tuple(numbers),
        inferred_pasal=tuple(inferred),
        pasal_gaps=tuple(_gaps(numbers)),
        headings_demoted=demoted,
        has_preamble=bool(preamble),
    )
    return _finish(lines), stats


def _render_plain(nodes: list[_Node]) -> str:
    levels = sorted({n.level for n in nodes if n.kind == "heading" and n.text})
    rank = {lvl: min(i + 1, 6) for i, lvl in enumerate(levels)}
    lines: list[str] = []
    for n in nodes:
        if n.kind == "blank":
            lines.append("")
        elif n.kind == "heading":
            if n.text:
                _emit(lines, f"{'#' * rank[n.level]} {n.text}", heading=True)
        else:
            lines.append(n.text)
    return _finish(lines)


def _first_heading(raw: str) -> str | None:
    for line in raw.split("\n"):
        m = _HEADING_RE.match(line.strip())
        if m:
            text = strip_markup(m.group(2))
            if text:
                return text
    return None


def normalize_markdown(raw: str) -> NormalizedText:
    """Normalize one source markdown document.

    Cleans HTML/images/page numbers, converts tables to text and, for regulations,
    rebuilds a consistent BAB (#) / Bagian (##) / Paragraf (###) / Pasal (####) hierarchy
    with a single ``# Pembukaan`` preamble section. Other documents keep their headings
    with levels re-ranked from ``#``. Deterministic and idempotent.

    Args:
        raw: Raw markdown text read from ``data/documents/*.md``.

    Returns:
        Normalized markdown plus structural statistics.
    """
    cleaned, n_tables = clean_text(raw)
    nodes = _parse(cleaned)
    detected = _infer_missing(_merge_titles(_detect(nodes)))
    has_pasal = any(n.struct is not None and n.struct.kind == "pasal" for n in detected)
    if has_pasal:
        markdown, stats = _render_regulation(detected)
        stats = NormalizationStats(**{**stats.__dict__, "tables_converted": n_tables})
    else:
        markdown = _render_plain(_parse(cleaned))
        stats = NormalizationStats(tables_converted=n_tables)
    return NormalizedText(markdown=markdown, first_heading=_first_heading(raw), stats=stats)
