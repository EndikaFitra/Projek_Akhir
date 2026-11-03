"""Read the source markdown corpus (`data/documents/*.md`) without modifying it."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

_REPLACEMENT_CHAR = "\ufffd"
_REPLACEMENT_BYTES = _REPLACEMENT_CHAR.encode("utf-8")


@dataclass(frozen=True)
class SourceDocument:
    """One raw source file.

    Attributes:
        stem: File name without the `.md` suffix.
        source_file: Path relative to the repo root in POSIX form (absolute if outside it).
        raw: Decoded text (UTF-8, undecodable bytes replaced by U+FFFD).
        sha256: Hex SHA-256 of the raw file bytes.
        replacements: Number of U+FFFD characters introduced by decoding.
    """

    stem: str
    source_file: str
    raw: str
    sha256: str
    replacements: int = 0


def relative_posix(path: Path, base: Path | None) -> str:
    """Render `path` relative to `base` (POSIX), falling back to the absolute path."""
    resolved = path.resolve()
    if base is not None:
        try:
            return resolved.relative_to(base.resolve()).as_posix()
        except ValueError:
            pass
    return resolved.as_posix()


def read_source(path: Path, repo_root: Path | None = None) -> SourceDocument:
    """Read one markdown file.

    Args:
        path: File to read.
        repo_root: Base for the relative `source_file`.

    Returns:
        The decoded source record.
    """
    data = path.read_bytes()
    text = data.decode("utf-8", errors="replace")
    replacements = text.count(_REPLACEMENT_CHAR) - data.count(_REPLACEMENT_BYTES)
    return SourceDocument(
        stem=path.stem,
        source_file=relative_posix(path, repo_root),
        raw=text,
        sha256=hashlib.sha256(data).hexdigest(),
        replacements=max(replacements, 0),
    )


def list_sources(documents_dir: Path) -> list[Path]:
    """Return the `*.md` files of `documents_dir` sorted by file name.

    Raises:
        FileNotFoundError: If `documents_dir` does not exist.
    """
    if not documents_dir.is_dir():
        raise FileNotFoundError(f"documents directory not found: {documents_dir}")
    return sorted((p for p in documents_dir.glob("*.md") if p.is_file()), key=lambda p: p.name)


def load_documents(documents_dir: Path, repo_root: Path | None = None) -> list[SourceDocument]:
    """Read every `*.md` file of `documents_dir`, sorted by file name.

    Args:
        documents_dir: Directory with source markdown files.
        repo_root: Base for the relative `source_file` of each record.

    Returns:
        Source records in file-name order.
    """
    return [read_source(p, repo_root) for p in list_sources(documents_dir)]
