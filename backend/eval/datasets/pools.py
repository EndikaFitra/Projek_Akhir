"""Quota allocation, excerpt pools and batch planning for draft generation.

The plan follows the type proportions in `docs/EVALUATION.md` § 3. Batches are
oversampled slightly because the LLM may skip an excerpt where the requested
question type does not apply; unused drafts are trimmed per type afterwards.
"""

from __future__ import annotations

import random
import re
from collections.abc import Iterable
from dataclasses import dataclass
from math import ceil

from eval.datasets.excerpt import (
    TABLE_PRIORITY_DOC_IDS,
    CorpusDoc,
    Excerpt,
    extract_excerpts,
    priority_rank,
)
from eval.datasets.schema import QUESTION_ORDER, TYPE_PROPORTIONS, QuestionType

_STOPWORDS = frozenset(
    [
        "adalah",
        "agar",
        "akan",
        "antar",
        "antara",
        "apabila",
        "atas",
        "atau",
        "bagi",
        "bahwa",
        "bawah",
        "begitu",
        "bekerja",
        "belajar",
        "berdasarkan",
        "berikut",
        "berhak",
        "bidang",
        "bila",
        "bukan",
        "dalam",
        "dari",
        "dengan",
        "di",
        "ke",
        "oleh",
        "pada",
        "para",
        "untuk",
        "sebagai",
        "sebagaimana",
        "dapat",
        "tidak",
        "harus",
        "wajib",
        "serta",
        "juga",
        "jika",
        "maka",
        "maupun",
        "mengenai",
        "menurut",
        "merupakan",
        "saat",
        "satu",
        "dua",
        "tiga",
        "sebagainya",
        "seterusnya",
        "hal",
        "dilakukan",
        "diberlakukan",
        "ditetapkan",
        "dimaksud",
        "pasal",
        "ayat",
        "huruf",
        "angka",
        "angka",
        "urutan",
        "peraturan",
        "keputusan",
        "nomor",
        "tahun",
        "tanggal",
        "pukul",
        "tempat",
        "mahasiswa",
        "akademik",
        "pens",
        "direktur",
        "perguruan",
        "tinggi",
        "program",
        "studi",
        "orang",
        "pihak",
        "lain",
        "lainnya",
        "sesuai",
        "ketentuan",
    ]
)


@dataclass(frozen=True)
class Pools:
    """Candidate excerpts grouped by generation strategy."""

    pasal: tuple[Excerpt, ...]
    tables: tuple[Excerpt, ...]
    multi_hop_pairs: tuple[tuple[Excerpt, Excerpt], ...]


@dataclass(frozen=True)
class Batch:
    """One LLM call: excerpts plus the number of items requested."""

    kind: QuestionType
    excerpts: tuple[Excerpt, ...]
    n_items: int


def allocate_quotas(target: int) -> dict[QuestionType, int]:
    """Allocate `target` items over the configured type proportions."""
    if target <= 0:
        return {kind: 0 for kind in QUESTION_ORDER}
    raw = {kind: target * TYPE_PROPORTIONS[kind] for kind in QUESTION_ORDER}
    counts = {kind: int(value) for kind, value in raw.items()}
    leftover = target - sum(counts.values())
    order = sorted(
        QUESTION_ORDER,
        key=lambda kind: (-(raw[kind] - counts[kind]), QUESTION_ORDER.index(kind)),
    )
    for kind in order[:leftover]:
        counts[kind] += 1
    return counts


def _shuffled(items: Iterable[Excerpt], rng: random.Random) -> list[Excerpt]:
    ordered = sorted(items, key=lambda item: (item.doc_id, item.label))
    rng.shuffle(ordered)
    return ordered


def _interleave(per_doc: dict[str, list[Excerpt]], doc_order: list[str]) -> list[Excerpt]:
    """Round-robin across documents so consecutive excerpts come from distinct docs."""
    queues = [per_doc[doc_id] for doc_id in doc_order if per_doc.get(doc_id)]
    ordered: list[Excerpt] = []
    while any(queues):
        for queue in queues:
            if queue:
                ordered.append(queue.pop(0))
    return ordered


def _content_tokens(text: str) -> set[str]:
    return {token for token in re.findall(r"[a-z]{4,}", text.lower()) if token not in _STOPWORDS}


def _topic_key(title: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", title.lower())[:3])


def _pair_allowed(
    first: Excerpt,
    second: Excerpt,
    tokens: dict[str, set[str]],
) -> bool:
    if first.doc_id == second.doc_id:
        return False
    # Two versions of the same regulation can contradict each other; multi-hop
    # items should combine complementary documents instead.
    if first.doc_id.startswith("peraturan-akademik") and second.doc_id.startswith(
        "peraturan-akademik"
    ):
        return False
    # Near-duplicates (e.g. SKEM Reguler vs PJJ) produce fake multi-hop items.
    if _topic_key(first.title) == _topic_key(second.title):
        return False
    tokens_a, tokens_b = tokens[first.key], tokens[second.key]
    union = tokens_a | tokens_b
    return not (union and len(tokens_a & tokens_b) / len(union) >= 0.6)


def _multi_hop_pairs(pasal: list[Excerpt]) -> list[tuple[Excerpt, Excerpt]]:
    tokens = {excerpt.key: _content_tokens(excerpt.text) for excerpt in pasal}
    scored: list[tuple[int, Excerpt, Excerpt]] = []
    for index, first in enumerate(pasal):
        for second in pasal[index + 1 :]:
            if not _pair_allowed(first, second, tokens):
                continue
            overlap = len(tokens[first.key] & tokens[second.key])
            if overlap:
                scored.append((overlap, first, second))
    scored.sort(key=lambda row: (-row[0], row[1].key, row[2].key))
    pairs = [(first, second) for _, first, second in scored]
    if len(pairs) < 4:
        # Fallback for tiny corpora (tests): accept unrelated distinct documents.
        for index, first in enumerate(pasal):
            for second in pasal[index + 1 :]:
                if _pair_allowed(first, second, tokens):
                    pairs.append((first, second))
    return pairs


def build_pools(
    documents: list[CorpusDoc],
    *,
    seed: int = 42,
    max_primary_docs: int = 10,
) -> Pools:
    """Extract excerpts and order them by priority and document diversity."""
    rng = random.Random(seed)
    by_doc: dict[str, list[Excerpt]] = {}
    table_excerpts: list[Excerpt] = []
    for document in documents:
        for excerpt in extract_excerpts(document):
            if excerpt.kind == "table":
                table_excerpts.append(excerpt)
            else:
                by_doc.setdefault(document.doc_id, []).append(excerpt)

    known = set(by_doc)
    ordered_docs = sorted(
        known,
        key=lambda doc_id: (priority_rank(doc_id), doc_id),
    )
    selected_docs = ordered_docs[:max_primary_docs]
    per_doc = {doc_id: _shuffled(by_doc[doc_id], rng) for doc_id in selected_docs}
    pasal = _interleave(per_doc, selected_docs)
    if len(pasal) < 30:
        # Small/test corpora: use everything that was extracted.
        remainder = [
            excerpt
            for doc_id in ordered_docs
            if doc_id not in per_doc
            for excerpt in _shuffled(by_doc[doc_id], rng)
        ]
        pasal.extend(remainder)

    table_excerpts.sort(
        key=lambda excerpt: (
            priority_rank(excerpt.doc_id, TABLE_PRIORITY_DOC_IDS),
            -excerpt.text.count("\n|"),
            excerpt.key,
        )
    )
    return Pools(
        pasal=tuple(pasal),
        tables=tuple(table_excerpts),
        multi_hop_pairs=tuple(_multi_hop_pairs(pasal)),
    )


def _plan_simple(
    kind: QuestionType,
    pool: tuple[Excerpt, ...],
    quota: int,
    *,
    excerpt_count: int,
    per_batch: int,
) -> list[Batch]:
    batches: list[Batch] = []
    cursor = 0
    remaining = quota
    while remaining > 0:
        chunk = pool[cursor : cursor + excerpt_count]
        cursor += excerpt_count
        if not chunk:
            break
        n_items = min(per_batch, remaining)
        batches.append(Batch(kind=kind, excerpts=tuple(chunk), n_items=n_items))
        remaining -= n_items
    return batches


def plan_batches(pools: Pools, target: int, *, oversample: float = 1.25) -> list[Batch]:
    """Build the LLM batch plan; generated items are trimmed to quotas later."""
    quotas = {kind: ceil(count * oversample) for kind, count in allocate_quotas(target).items()}
    batches: list[Batch] = []
    batches.extend(
        _plan_simple(
            QuestionType.FACTUAL,
            pools.pasal,
            quotas[QuestionType.FACTUAL],
            excerpt_count=3,
            per_batch=4,
        )
    )
    batches.extend(
        _plan_simple(
            QuestionType.PROCEDURAL,
            pools.pasal,
            quotas[QuestionType.PROCEDURAL],
            excerpt_count=2,
            per_batch=3,
        )
    )
    remaining = quotas[QuestionType.MULTI_HOP]
    for first, second in pools.multi_hop_pairs:
        if remaining <= 0:
            break
        n_items = min(2, remaining)
        batches.append(
            Batch(
                kind=QuestionType.MULTI_HOP,
                excerpts=(first, second),
                n_items=n_items,
            )
        )
        remaining -= n_items
    batches.extend(
        _plan_simple(
            QuestionType.TABULAR,
            pools.tables,
            quotas[QuestionType.TABULAR],
            excerpt_count=1,
            per_batch=2,
        )
    )
    batches.extend(
        _plan_simple(
            QuestionType.UNANSWERABLE,
            pools.pasal,
            quotas[QuestionType.UNANSWERABLE],
            excerpt_count=3,
            per_batch=3,
        )
    )
    return batches
