"""Reciprocal Rank Fusion.

score(d) = sum over lists of 1 / (k + rank_in_list(d)), rank starting at 1.
RRF only uses ranks, so cosine distances and ts_rank scores (different scales)
never need to be normalised against each other.
"""

from collections.abc import Hashable, Sequence


def reciprocal_rank_fusion[K: Hashable](
    ranked_lists: Sequence[Sequence[K]], *, k: int = 60, limit: int | None = None
) -> list[tuple[K, float]]:
    scores: dict[K, float] = {}
    for ranked in ranked_lists:
        for rank, key in enumerate(ranked, start=1):
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
    # sorted() is stable, so ties keep first-seen order (vector leg first).
    fused = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    return fused[:limit] if limit is not None else fused
