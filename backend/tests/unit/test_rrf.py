"""Tests for `rag.retrieval.rrf`."""

from rag.retrieval.rrf import reciprocal_rank_fusion


def test_fuses_two_rankings() -> None:
    fused = dict(reciprocal_rank_fusion([["a", "b"], ["b", "c"]], k=60))
    assert fused["a"] == 1 / 61
    assert fused["b"] == 1 / 62 + 1 / 61
    assert fused["c"] == 1 / 62


def test_orders_by_score() -> None:
    fused = reciprocal_rank_fusion([["a", "b"], ["b", "c"]], k=60)
    assert [chunk_id for chunk_id, _ in fused] == ["b", "a", "c"]


def test_ties_keep_first_appearance_order() -> None:
    fused = reciprocal_rank_fusion([["a"], ["b"]], k=60)
    assert [chunk_id for chunk_id, _ in fused] == ["a", "b"]


def test_single_ranking_is_preserved() -> None:
    fused = reciprocal_rank_fusion([["x", "y", "z"]], k=60)
    assert [chunk_id for chunk_id, _ in fused] == ["x", "y", "z"]


def test_empty_input() -> None:
    assert reciprocal_rank_fusion([]) == []
    assert reciprocal_rank_fusion([[], []]) == []


def test_k_changes_score_magnitude() -> None:
    small = dict(reciprocal_rank_fusion([["a"]], k=1))
    large = dict(reciprocal_rank_fusion([["a"]], k=100))
    assert small["a"] > large["a"]
