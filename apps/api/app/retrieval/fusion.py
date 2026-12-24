from collections.abc import Hashable, Sequence

K = 60


def reciprocal_rank_fusion[T: Hashable](rankings: Sequence[Sequence[T]], k: int = K) -> list[T]:
    """Merge rankings by summing 1 / (k + rank). Ranks start at 1.

    Only positions matter, so cosine distances and keyword scores never need a common scale.
    """
    scores: dict[T, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1 / (k + rank)
    return sorted(scores, key=lambda item: -scores[item])
