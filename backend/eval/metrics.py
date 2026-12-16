"""Deterministic retrieval metrics and refusal detection (TASK-10).

RAGAS covers generation quality; these cheap non-LLM metrics complement it:
Hit@5 and MRR measure whether a retrieved chunk overlaps a ground-truth
excerpt (token-F1 >= 0.5), and refusal detection scores ``unanswerable`` items.
"""

from __future__ import annotations

import math
import re
import statistics
from collections.abc import Sequence

from rag.generation.prompts import REFUSAL_ANSWER

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_REFUSAL_MARKER = "tidak ditemukan dalam dokumen peraturan"
MATCH_F1_THRESHOLD = 0.5


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokens (punctuation and whitespace dropped)."""
    return _TOKEN_RE.findall(text.lower())


def token_f1(left: str, right: str) -> float:
    """Symmetric token-level F1 between two strings (0.0 when either is empty)."""
    tokens_left = tokenize(left)
    tokens_right = tokenize(right)
    if not tokens_left or not tokens_right:
        return 0.0
    counts_left: dict[str, int] = {}
    for token in tokens_left:
        counts_left[token] = counts_left.get(token, 0) + 1
    overlap = 0
    for token in tokens_right:
        remaining = counts_left.get(token, 0)
        if remaining:
            overlap += 1
            counts_left[token] = remaining - 1
    if overlap == 0:
        return 0.0
    precision = overlap / len(tokens_right)
    recall = overlap / len(tokens_left)
    return 2 * precision * recall / (precision + recall)


def context_matches(
    retrieved: str,
    references: Sequence[str],
    *,
    threshold: float = MATCH_F1_THRESHOLD,
) -> bool:
    """True when ``retrieved`` reaches ``threshold`` token-F1 with any reference."""
    return any(token_f1(retrieved, reference) >= threshold for reference in references)


def retrieval_metrics(
    retrieved: Sequence[str],
    references: Sequence[str],
    *,
    k: int = 5,
    threshold: float = MATCH_F1_THRESHOLD,
) -> dict[str, float]:
    """Hit@k and reciprocal rank of the first matching retrieved context.

    ``unanswerable`` items have no reference contexts and are scored 0.0 so the
    column stays numeric; callers should exclude them from aggregates.
    """
    if not references or not retrieved:
        return {"hit_at_5": 0.0, "mrr": 0.0}
    top = list(retrieved)[:k]
    for rank, text in enumerate(top, start=1):
        if context_matches(text, references, threshold=threshold):
            return {"hit_at_5": 1.0, "mrr": 1.0 / rank}
    return {"hit_at_5": 0.0, "mrr": 0.0}


def is_refusal(answer: str) -> bool:
    """True when the answer contains the canonical out-of-corpus refusal."""
    normalized = " ".join(answer.lower().split())
    return _REFUSAL_MARKER in normalized or REFUSAL_ANSWER.lower() in normalized


def percentile(values: Sequence[float], fraction: float) -> float:
    """Nearest-rank percentile (``fraction`` in ``[0, 1]``); 0.0 for empty input."""
    if not values:
        return 0.0
    if fraction <= 0:
        return float(min(values))
    if fraction >= 1:
        return float(max(values))
    ordered = sorted(values)
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return float(ordered[index])


def mean_std(values: Sequence[float]) -> tuple[float | None, float | None, int]:
    """Mean, sample standard deviation and count (``None`` when empty)."""
    usable = [float(value) for value in values if not math.isnan(float(value))]
    if not usable:
        return None, None, 0
    if len(usable) == 1:
        return usable[0], 0.0, 1
    return statistics.fmean(usable), statistics.stdev(usable), len(usable)
