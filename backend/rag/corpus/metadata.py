"""Document metadata: manifest/category joins, `doc_id` slugs, titles and years."""

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

YEAR_MIN = 1945
YEAR_MAX = 2035

_SLUG_INVALID = re.compile(r"[^a-z0-9-]+")
_SLUG_DASHES = re.compile(r"-{2,}")
# A 4-digit number delimited by start/end, separators `-`/`_`/space, or non-alphanumerics.
_YEAR_RE = re.compile(r"(?<![0-9A-Za-z])(\d{4})(?![0-9A-Za-z])")


class DocIdCollisionError(ValueError):
    """Two different source stems map to the same `doc_id` slug."""


@dataclass(frozen=True)
class ManifestEntry:
    """Subset of a `data/manifest.json` entry used by the corpus build."""

    title: str | None
    download_url: str | None
    relative_path: str


@dataclass
class CategoryIndex:
    """Mapping stem → category folder plus warnings for ambiguous stems."""

    by_stem: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def slugify(stem: str) -> str:
    """Return the `doc_id` slug of a file stem.

    Lowercases, maps every char outside `[a-z0-9-]` to `-`, collapses repeats and strips `-`.

    Raises:
        ValueError: If the slug is empty.
    """
    slug = _SLUG_INVALID.sub("-", stem.lower())
    slug = _SLUG_DASHES.sub("-", slug).strip("-")
    if not slug:
        raise ValueError(f"cannot derive doc_id from stem {stem!r}")
    return slug


def assign_doc_ids(stems: Iterable[str]) -> dict[str, str]:
    """Map each stem to its `doc_id`.

    Raises:
        DocIdCollisionError: If two distinct stems produce the same slug.
    """
    result: dict[str, str] = {}
    owner: dict[str, str] = {}
    for stem in stems:
        doc_id = slugify(stem)
        if doc_id in owner and owner[doc_id] != stem:
            raise DocIdCollisionError(
                f"doc_id {doc_id!r} produced by both {owner[doc_id]!r} and {stem!r}"
            )
        owner[doc_id] = stem
        result[stem] = doc_id
    return result


def extract_year(*candidates: str | None) -> int | None:
    """Return the first 4-digit year in [1945, 2035] found in the candidates, in order.

    Args:
        candidates: Strings to search (typically stem, then title).
    """
    for text in candidates:
        if not text:
            continue
        for match in _YEAR_RE.finditer(text):
            year = int(match.group(1))
            if YEAR_MIN <= year <= YEAR_MAX:
                return year
    return None


def choose_title(manifest_title: str | None, first_heading: str | None, stem: str) -> str:
    """Return the manifest title, else the first source heading, else the stem."""
    for candidate in (manifest_title, first_heading):
        if candidate and candidate.strip():
            return " ".join(candidate.split())
    return stem


def load_manifest_index(manifest_path: Path) -> dict[str, ManifestEntry]:
    """Index `manifest.json` entries by the basename stem of `relative_path`.

    When a stem occurs more than once the first entry wins.

    Raises:
        FileNotFoundError: If the manifest does not exist.
        ValueError: If the manifest is not a JSON list.
    """
    data: object = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"manifest must be a JSON list: {manifest_path}")
    index: dict[str, ManifestEntry] = {}
    for item in data:
        if not isinstance(item, dict):
            continue
        rel = item.get("relative_path")
        if not isinstance(rel, str) or not rel:
            continue
        stem = PurePosixPath(rel.replace("\\", "/")).stem
        if stem in index:
            continue
        title = item.get("title")
        url = item.get("download_url")
        index[stem] = ManifestEntry(
            title=title if isinstance(title, str) else None,
            download_url=url if isinstance(url, str) else None,
            relative_path=rel,
        )
    return index


def load_category_index(by_type_dir: Path) -> CategoryIndex:
    """Map file stems to their top-level category folder under `documents_by_type/`.

    Files are searched recursively (sub-folders inherit the top-level category). If a
    stem appears in more than one category the sorted-first one is used and a warning is
    recorded. A missing directory yields an empty index with a warning.
    """
    index = CategoryIndex()
    if not by_type_dir.is_dir():
        index.warnings.append(f"direktori kategori tidak ditemukan: {by_type_dir}")
        return index
    folders: dict[str, set[str]] = {}
    for folder in sorted(p for p in by_type_dir.iterdir() if p.is_dir()):
        # Category = top-level folder; files may sit in nested sub-folders.
        for file in folder.rglob("*"):
            if file.is_file():
                folders.setdefault(file.stem, set()).add(folder.name)
    for stem in sorted(folders):
        names = sorted(folders[stem])
        index.by_stem[stem] = names[0]
        if len(names) > 1:
            index.warnings.append(
                f"stem {stem!r} ada di {len(names)} kategori ({', '.join(names)}); "
                f"dipakai {names[0]!r}"
            )
    return index
