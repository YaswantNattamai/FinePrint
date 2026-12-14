import pytest

from app.retrieval.fusion import reciprocal_rank_fusion


def test_item_in_both_lists_beats_item_in_one():
    fused = reciprocal_rank_fusion([["a", "b"], ["b", "c"]], k=60)
    assert [key for key, _ in fused][0] == "b"


def test_scores_follow_formula():
    fused = dict(reciprocal_rank_fusion([["a", "b"], ["b"]], k=60))
    assert fused["a"] == pytest.approx(1 / 61)
    assert fused["b"] == pytest.approx(1 / 62 + 1 / 61)


def test_limit_and_empty_lists():
    assert reciprocal_rank_fusion([[], []]) == []
    assert len(reciprocal_rank_fusion([["a", "b", "c"]], limit=2)) == 2


def test_ties_keep_first_seen_order():
    fused = reciprocal_rank_fusion([["x"], ["y"]])
    assert [key for key, _ in fused] == ["x", "y"]
