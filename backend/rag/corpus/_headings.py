"""Structural heading patterns for Indonesian regulations (BAB / Bagian / Paragraf / Pasal)."""

import re
from dataclasses import dataclass
from typing import Literal

StructKind = Literal["bab", "bagian", "paragraf", "pasal"]

LEVELS: dict[StructKind, int] = {"bab": 1, "bagian": 2, "paragraf": 3, "pasal": 4}

_ROMAN = r"(?i:[IVXLC]+)"
_ORDINAL = r"(?i:Ke[a-z]+)"
# Title must not start with lowercase/punctuation, so "Pasal 15 ayat (1) ..." is not a heading.
_TITLE = r"(?:\s+(?P<title>[^\s(,.;:a-z].*?))?"

_BAB_RE = re.compile(rf"^(?i:BAB)\s+(?P<num>{_ROMAN}|\d+)\b{_TITLE}\s*$")
_BAGIAN_RE = re.compile(rf"^(?i:Bagian)\s+(?P<num>{_ORDINAL}|\d+)\b{_TITLE}\s*$")
_PARAGRAF_RE = re.compile(rf"^(?i:Paragraf)\s+(?P<num>\d+|{_ORDINAL})\b{_TITLE}\s*$")
_PASAL_RE = re.compile(rf"^(?i:Pasal)\s+(?P<num>\d+[A-Z]?)\b{_TITLE}\s*$")
_EMBEDDED_PASAL_RE = re.compile(r"\s+Pasal\s+(?P<num>\d+)\s+(?P<title>[A-Z][^.;:]*?)\s*$")
_BOLD_RE = re.compile(r"\*\*|__")
_WS_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class Structural:
    """A recognized structural heading."""

    kind: StructKind
    num: str
    title: str

    @property
    def level(self) -> int:
        return LEVELS[self.kind]

    def render(self) -> str:
        label = {"bab": "BAB", "bagian": "Bagian", "paragraf": "Paragraf", "pasal": "Pasal"}
        head = f"{label[self.kind]} {self.num}"
        return f"{'#' * self.level} {head} {self.title}".rstrip()


def strip_markup(text: str) -> str:
    """Remove bold markers and collapse whitespace."""
    return _WS_RE.sub(" ", _BOLD_RE.sub("", text)).strip()


def _norm_num(kind: StructKind, num: str) -> str:
    if kind == "bab" and not num.isdigit():
        return num.upper()
    if kind in ("bagian", "paragraf") and not num.isdigit():
        return num.capitalize()
    return num.upper()


def match_structural(text: str) -> Structural | None:
    """Match a full heading/line text against the structural patterns."""
    text = strip_markup(text)
    for kind, pattern in (
        ("bab", _BAB_RE),
        ("bagian", _BAGIAN_RE),
        ("paragraf", _PARAGRAF_RE),
        ("pasal", _PASAL_RE),
    ):
        m = pattern.match(text)
        if m:
            k: StructKind = kind  # type: ignore[assignment]
            title = (m.group("title") or "").strip()
            return Structural(k, _norm_num(k, m.group("num")), title)
    return None


def split_embedded_pasal(text: str, expected: int) -> tuple[str, Structural] | None:
    """Split ``"<prefix> Pasal N Title"`` when N equals ``expected``.

    Returns:
        ``(prefix, pasal)`` or ``None`` when no matching trailing Pasal is present.
    """
    text = strip_markup(text)
    m = _EMBEDDED_PASAL_RE.search(text)
    if not m or int(m.group("num")) != expected:
        return None
    prefix = text[: m.start()].strip()
    if not prefix:
        return None
    return prefix, Structural("pasal", m.group("num"), m.group("title").strip())


def pasal_int(num: str) -> int | None:
    """Integer value of a Pasal number without letter suffix (``"5A"`` -> ``None``)."""
    return int(num) if num.isdigit() else None
