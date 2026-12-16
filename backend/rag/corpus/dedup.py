"""Exact and near-duplicate detection on normalized markdown.

* Exact: SHA-256 of the lowercased, whitespace-collapsed text is equal.
* Near: Jaccard similarity of word 5-gram shingle sets ≥ `threshold` (default 0.96).
* Documents with different known years are never duplicates.

Matching pairs are grouped with union-find; per cluster the canonical document is the
one with the longest normalized text (tie → smallest `doc_id`).
"""

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass, field

# 0.96: legitimate near-duplicates in the corpus score ≥ 0.968, while SKs for different
# study programmes built from the same template score 0.925-0.958 (TASK-02 decision).
DEFAULT_THRESHOLD = 0.96
SHINGLE_SIZE = 5

_WORD_RE = re.compile(r"\w+")


@dataclass(frozen=True)
class DuplicatePair:
    """Two documents judged duplicates (`doc_a < doc_b`)."""

    doc_a: str
    doc_b: str
    score: float
    kind: str  # "exact" | "near"


@dataclass(frozen=True)
class DuplicateCluster:
    """A group of duplicates with its canonical member."""

    canonical: str
    members: tuple[str, ...]  # sorted, includes canonical


@dataclass
class DedupResult:
    """Output of `find_duplicates()`.

    Attributes:
        duplicate_of: doc_id → canonical doc_id for every non-canonical duplicate.
        pairs: All matching pairs with their scores (sorted).
        clusters: Clusters of size ≥ 2 (sorted by canonical doc_id).
    """

    duplicate_of: dict[str, str] = field(default_factory=dict)
    pairs: list[DuplicatePair] = field(default_factory=list)
    clusters: list[DuplicateCluster] = field(default_factory=list)


def exact_key(text: str) -> str:
    """SHA-256 of `text` lowercased with whitespace collapsed to single spaces."""
    collapsed = " ".join(text.lower().split())
    return hashlib.sha256(collapsed.encode("utf-8")).hexdigest()


def shingles(text: str, size: int = SHINGLE_SIZE) -> frozenset[str]:
    """Word `size`-gram shingle set of `text` (lowercased).

    Texts shorter than `size` words yield a single shingle with all their words.
    """
    words = _WORD_RE.findall(text.lower())
    if not words:
        return frozenset()
    if len(words) < size:
        return frozenset({" ".join(words)})
    return frozenset(" ".join(words[i : i + size]) for i in range(len(words) - size + 1))


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    """Jaccard similarity of two sets (0.0 when both are empty)."""
    if not a and not b:
        return 0.0
    inter = len(a & b)
    return inter / (len(a) + len(b) - inter)


class _UnionFind:
    def __init__(self, items: list[str]) -> None:
        self.parent = {item: item for item in items}

    def find(self, item: str) -> str:
        root = item
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[item] != root:
            self.parent[item], item = root, self.parent[item]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if rb < ra:
                ra, rb = rb, ra
            self.parent[rb] = ra


def _years_conflict(years: Mapping[str, int | None], a: str, b: str) -> bool:
    ya, yb = years.get(a), years.get(b)
    return ya is not None and yb is not None and ya != yb


def find_duplicates(
    texts: Mapping[str, str],
    threshold: float = DEFAULT_THRESHOLD,
    years: Mapping[str, int | None] | None = None,
) -> DedupResult:
    """Detect exact and near-duplicates among normalized documents.

    Args:
        texts: doc_id → normalized markdown.
        threshold: Minimum Jaccard similarity for a near-duplicate.
        years: Optional doc_id → document year. Two documents whose years are both known
            and differ are never duplicates (e.g. successive editions of a regulation).

    Returns:
        Duplicate mapping, matching pairs and clusters.
    """
    years = years or {}
    ids = sorted(texts)
    uf = _UnionFind(ids)
    pairs: list[DuplicatePair] = []

    keys = {doc_id: exact_key(texts[doc_id]) for doc_id in ids}
    sets = {doc_id: shingles(texts[doc_id]) for doc_id in ids}
    # Sort by set size so the size-ratio bound lets us break out of the inner loop early.
    order = sorted(ids, key=lambda d: (len(sets[d]), d))

    for i, a in enumerate(order):
        size_a = len(sets[a])
        for b in order[i + 1 :]:
            size_b = len(sets[b])
            if _years_conflict(years, a, b):
                continue
            if keys[a] == keys[b]:
                first, second = sorted((a, b))
                pairs.append(DuplicatePair(first, second, 1.0, "exact"))
                uf.union(a, b)
                continue
            if size_b == 0:
                continue  # both empty but not exact duplicates: never near-duplicates
            if size_a / size_b < threshold:
                # Sizes only grow from here, so every later b is also impossible —
                # except exact matches, which have identical sets and therefore equal size.
                break
            score = jaccard(sets[a], sets[b])
            if score >= threshold:
                first, second = sorted((a, b))
                pairs.append(DuplicatePair(first, second, round(score, 4), "near"))
                uf.union(a, b)

    groups: dict[str, list[str]] = {}
    for doc_id in ids:
        groups.setdefault(uf.find(doc_id), []).append(doc_id)

    result = DedupResult(pairs=sorted(pairs, key=lambda p: (p.doc_a, p.doc_b)))
    for members in groups.values():
        if len(members) < 2:
            continue
        canonical = min(members, key=lambda d: (-len(texts[d]), d))
        result.clusters.append(DuplicateCluster(canonical, tuple(sorted(members))))
        for doc_id in members:
            if doc_id != canonical:
                result.duplicate_of[doc_id] = canonical
    result.clusters.sort(key=lambda c: c.canonical)
    return result
