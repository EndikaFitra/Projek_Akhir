"""Low-level text cleaning for corpus normalization: HTML tables, images, tags, page numbers."""

import html
import re
from html.parser import HTMLParser

_TABLE_RE = re.compile(r"<table\b.*?(?:</table\s*>|\Z)", re.IGNORECASE | re.DOTALL)
_IMG_TAG_RE = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
_MD_IMG_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_BR_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
_TAG_RE = re.compile(r"</?[a-zA-Z][a-zA-Z0-9]*\b[^>]*>")
_WS_RE = re.compile(r"[ \t\u00a0]+")
_PAGE_NUMBER_RE = re.compile(
    r"^\s*(?:-\s*\d{1,4}\s*-|\d{1,4}|halaman\s+\d{1,4}(?:\s+dari\s+\d{1,4})?)\s*$",
    re.IGNORECASE,
)


class _TableParser(HTMLParser):
    """Collect table rows as lists of cell texts. Tolerates unclosed tags."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self._close_row()
            self._row = []
        elif tag in ("td", "th"):
            self._close_cell()
            if self._row is None:
                self._row = []
            self._cell = []
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th"):
            self._close_cell()
        elif tag in ("tr", "table"):
            self._close_row()

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)

    def _close_cell(self) -> None:
        if self._cell is not None and self._row is not None:
            self._row.append(_WS_RE.sub(" ", " ".join(self._cell)).strip())
        self._cell = None

    def _close_row(self) -> None:
        self._close_cell()
        if self._row is not None:
            cells = [c for c in self._row if c]
            if cells:
                self.rows.append(cells)
        self._row = None

    def finish(self) -> list[list[str]]:
        self.close()
        self._close_row()
        return self.rows


def table_to_text(table_html: str) -> str:
    """Convert one HTML table to plain text: one line per row, cells joined by ``" | "``."""
    parser = _TableParser()
    parser.feed(table_html)
    return "\n".join(" | ".join(row) for row in parser.finish())


def convert_tables(text: str) -> tuple[str, int]:
    """Replace every HTML ``<table>`` with its plain-text form.

    Returns:
        The converted text and the number of tables converted.
    """
    count = 0

    def _sub(match: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return "\n\n" + table_to_text(match.group(0)) + "\n\n"

    return _TABLE_RE.sub(_sub, text), count


def clean_text(raw: str) -> tuple[str, int]:
    """Apply all line-independent cleaning steps.

    Removes images, converts tables and ``<br>``, strips leftover tags, unescapes HTML
    entities, drops standalone page numbers, trims trailing spaces and collapses blank runs.

    Returns:
        Cleaned text and the number of HTML tables converted.
    """
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = _IMG_TAG_RE.sub("", text)
    text = _MD_IMG_RE.sub("", text)
    text, n_tables = convert_tables(text)
    text = _BR_RE.sub("\n", text)
    text = _TAG_RE.sub("", text)
    text = html.unescape(text)
    lines: list[str] = []
    for line in text.split("\n"):
        line = _WS_RE.sub(" ", line).strip()
        if _PAGE_NUMBER_RE.match(line):
            continue
        lines.append(line)
    out: list[str] = []
    for line in lines:
        if not line and (not out or not out[-1]):
            continue
        out.append(line)
    return "\n".join(out).strip("\n"), n_tables
