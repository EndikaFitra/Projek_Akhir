"""Persistent judge cache so resumed runs never re-pay for scored items.

Each record is one metric for one item/method. The key hashes every input that
can change the score (metric, judge model, question, answer, contexts,
reference), so editing a prompt or regenerating an answer produces new keys and
the old entries are simply ignored.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

CACHE_FILENAME = "judge_cache.jsonl"


def cache_key(
    *,
    metric: str,
    model: str,
    method: str,
    item_id: str,
    question: str,
    answer: str,
    contexts: Sequence[str],
    reference: str,
) -> str:
    """Stable SHA-256 key for one metric evaluation."""
    payload = {
        "metric": metric,
        "model": model,
        "method": method,
        "item_id": item_id,
        "question": question,
        "answer": answer,
        "contexts": list(contexts),
        "reference": reference,
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class JudgeCache:
    """Append-only JSONL cache keyed by `cache_key`."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._values: dict[str, float | None] = {}
        self._loaded = False

    def load(self) -> None:
        """Read existing entries; later duplicates win."""
        self._loaded = True
        if not self.path.is_file():
            return
        with self.path.open(encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    record: Any = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(record, dict):
                    continue
                key = record.get("key")
                if isinstance(key, str):
                    raw = record.get("value")
                    self._values[key] = float(raw) if isinstance(raw, (int, float)) else None

    def has(self, key: str) -> bool:
        """True when ``key`` was already scored (including a cached ``None``)."""
        if not self._loaded:
            self.load()
        return key in self._values

    def get(self, key: str) -> float | None:
        """Return the cached value (``None`` means NaN/missing)."""
        if not self._loaded:
            self.load()
        return self._values.get(key)

    def put(self, key: str, value: float | None, *, metric: str, method: str, item_id: str) -> None:
        """Store one score and append it to disk."""
        self._values[key] = value
        record = {
            "key": key,
            "metric": metric,
            "method": method,
            "item_id": item_id,
            "value": value,
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
