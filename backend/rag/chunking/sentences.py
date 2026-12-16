"""Indonesian-aware sentence splitter for semantic chunking (docs/RAG_PIPELINE.md § 2.3).

Returns character spans instead of strings so chunk offsets into the source markdown are
preserved. Rules:

* every line break is a boundary — ayat ``(n)`` lines, ``a.`` / ``1.`` / ``-`` list
  items and markdown headings are sentences of their own;
* within a line, a sentence ends after ``.``, ``?`` or ``!`` (optionally followed by
  closing ``)"'``/``]``) and whitespace, except after a period when
  - the preceding token is a common Indonesian abbreviation (``dst.``, ``dll.``, ``No.``,
    ``Prof.``, ``S.H.``…) or a dotted abbreviation such as ``s.d.`` / ``M.Kom.``,
  - the preceding token is an enumerator: a single letter, a 1-3 digit number or a
    roman numeral up to XL (``a.``, ``12.``, ``IV.``),
  - the next non-space character is a digit (``No. 12``, ``1. 5``).
"""

import re

ABBREVIATIONS: frozenset[str] = frozenset(
    {
        "dst",
        "dll",
        "dsb",
        "dkk",
        "dg",
        "dgn",
        "yth",
        "no",
        "hlm",
        "tgl",
        "prof",
        "dr",
        "ir",
        "drs",
        "dra",
        "st",
        "mt",
        "msi",
        "mkom",
        "phd",
        "sh",
        "se",
        "spd",
        "mpd",
        "jl",
        "kec",
        "kab",
        "tel",
        "telp",
        "ttd",
        "lamp",
        "ket",
        "bpk",
        "ibu",
        "sdr",
        "rp",
    }
)
"""Abbreviations (lower case, without periods) after which a period does not end a sentence."""

_DOTTED_ABBREVIATIONS: frozenset[str] = frozenset({"an", "up", "sd"})
"""Abbreviations only recognised in their dotted form (``a.n.``, ``u.p.``, ``s.d.``)."""

_LINE_RE = re.compile(r"[^\n]+")
_TERMINATOR_RE = re.compile("[.?!][)\"'\\]\u201d\u2019]*(?=\\s)")
_ROMAN_RE = re.compile(r"^(?:xl|x{0,3})(?:ix|iv|v?i{0,3})$")
_DOTTED_SEGMENT_RE = re.compile(r"^[a-z]{1,3}$")
_OPENERS = "([{\"'\u201c\u2018"


def _is_abbreviation(token: str) -> bool:
    """Whether a period after ``token`` belongs to the token rather than ending a sentence."""
    word = token.lstrip(_OPENERS).lower()
    if not word:
        return False
    if "." in word:
        segments = word.split(".")
        compact = "".join(segments)
        if compact in ABBREVIATIONS or compact in _DOTTED_ABBREVIATIONS:
            return True
        # Academic titles such as ``S.Kom.`` / ``M.T.`` / ``Ph.D.``: short alphabetic
        # segments, at least one of them a single letter (so ``pens.ac.id`` is not one).
        return all(_DOTTED_SEGMENT_RE.match(s) for s in segments) and any(
            len(s) == 1 for s in segments
        )
    if word in ABBREVIATIONS:
        return True
    if len(word) == 1 and word.isalpha():
        return True
    if word.isdigit() and len(word) <= 3:
        return True
    return bool(_ROMAN_RE.match(word))


def _is_boundary(line: str, match: re.Match[str]) -> bool:
    """Whether the terminator ``match`` inside ``line`` ends a sentence."""
    if match.group()[0] != ".":
        return True
    pos = match.start()
    nxt = match.end()
    while nxt < len(line) and line[nxt].isspace():
        nxt += 1
    if nxt < len(line) and line[nxt].isdigit():
        return False
    begin = pos
    while begin > 0 and not line[begin - 1].isspace():
        begin -= 1
    return not _is_abbreviation(line[begin:pos])


def _trim(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def split_sentences(text: str) -> list[tuple[int, int]]:
    """Split ``text`` into sentence spans.

    Args:
        text: Normalized markdown.

    Returns:
        ``(start, end)`` offsets of non-blank sentences in source order. Each
        ``text[start:end]`` has no leading/trailing whitespace, and together the spans
        cover every non-whitespace character of ``text``.
    """
    spans: list[tuple[int, int]] = []
    for line_match in _LINE_RE.finditer(text):
        line = line_match.group()
        base = line_match.start()
        cursor = 0
        for term in _TERMINATOR_RE.finditer(line):
            if not _is_boundary(line, term):
                continue
            s, e = _trim(line, cursor, term.end())
            if s < e:
                spans.append((base + s, base + e))
            cursor = term.end()
        s, e = _trim(line, cursor, len(line))
        if s < e:
            spans.append((base + s, base + e))
    return spans
