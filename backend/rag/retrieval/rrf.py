"""Reciprocal Rank Fusion (docs/RAG_PIPELINE.md § 6)."""

from collections.abc import Sequence


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[str]], k: int = 60
) -> list[tuple[str, float]]:
    """Fuse ranked chunk-id lists. Score = Σ 1/(k + rank), rank starts at 1.

    Ids present in several rankings add their contributions. Ties keep the order in
    which ids first appeared (Python's stable sort over the insertion-ordered dict).

    Args:
        rankings: One ordered chunk-id list per retriever (dense, sparse, ...).
        k: RRF constant (60 by default).

    Returns:
        ``(chunk_id, score)`` pairs, highest score first.
    """
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
