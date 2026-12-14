"""Validated test-set loading and controlled-variable digests (TASK-10).

The experiment runner accepts only items with ``validated=true`` (the builder
already enforces this) and records every controlled variable so runs are
comparable across chunking methods. This module contains the pure helpers; the
CLI lives in `eval.run`.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from eval.datasets.schema import QuestionItem, Split

TESTSET_FILENAME = "testset_v1.jsonl"
DEFAULT_TESTSET = Path(__file__).resolve().parent / "datasets" / TESTSET_FILENAME


def sha256_file(path: Path) -> str:
    """Return the SHA-256 hex digest of ``path``."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_documents(testset: Path) -> list[QuestionItem]:
    """Load and validate every line of ``testset``.

    Raises:
        FileNotFoundError: If the test set does not exist yet.
        ValueError: If a line is not a valid `QuestionItem` or is not validated.
    """
    if not testset.is_file():
        raise FileNotFoundError(
            f"{testset} tidak ada — selesaikan review TASK-09 dan jalankan "
            "`uv run python -m eval.datasets.build_testset` dulu"
        )
    items: list[QuestionItem] = []
    with testset.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                item = QuestionItem.model_validate_json(line)
            except ValueError as exc:
                raise ValueError(f"baris {number} tidak valid: {exc}") from exc
            if not item.validated:
                raise ValueError(f"baris {number} ({item.id}) belum validated=true")
            items.append(item)
    if not items:
        raise ValueError(f"test set kosong: {testset}")
    return items


def filter_split(items: list[QuestionItem], split: str) -> list[QuestionItem]:
    """Keep items from ``split``; ``all`` keeps everything."""
    if split == "all":
        return list(items)
    wanted = Split(split)
    selected = [item for item in items if item.split is wanted]
    if not selected:
        raise ValueError(f"tidak ada item dengan split {split!r}")
    return selected


def testset_digest(testset: Path) -> str:
    """SHA-256 of the test-set file (part of the controlled-variable record)."""
    return sha256_file(testset)


def read_json(path: Path) -> dict[str, Any]:
    """Read a JSON object, returning an empty dict when the file is absent."""
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as handle:
        value: Any = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{path} bukan objek JSON")
    return value


def corpus_digest(artifacts_dir: Path) -> str:
    """Corpus digest recorded by `rag.cli normalize`."""
    manifest = read_json(artifacts_dir / "corpus" / "manifest.json")
    digest = manifest.get("corpus_digest")
    return str(digest) if digest else "unknown"


def chunk_records(artifacts_dir: Path) -> dict[str, dict[str, Any]]:
    """Per-method chunk metadata from ``artifacts/chunks/manifest.json``."""
    manifest = read_json(artifacts_dir / "chunks" / "manifest.json")
    methods = manifest.get("methods")
    if not isinstance(methods, dict):
        return {}
    return {str(name): dict(record) for name, record in methods.items() if isinstance(record, dict)}
