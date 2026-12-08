"""Reproducible ranking evaluation on explicitly labeled synthetic examples."""

from __future__ import annotations

import math


def precision_at_k(ranked_ids: list[str], relevant_ids: set[str], k: int) -> float:
    if k <= 0:
        raise ValueError("k must be a positive integer.")
    return sum(candidate in relevant_ids for candidate in ranked_ids[:k]) / k


def ndcg_at_k(ranked_ids: list[str], relevance: dict[str, int], k: int) -> float:
    if k <= 0:
        raise ValueError("k must be a positive integer.")

    def dcg(gains: list[int]) -> float:
        return sum((2**gain - 1) / math.log2(index + 2) for index, gain in enumerate(gains))

    actual = dcg([relevance.get(candidate, 0) for candidate in ranked_ids[:k]])
    ideal = dcg(sorted(relevance.values(), reverse=True)[:k])
    return actual / ideal if ideal else 0.0


def evaluate_rankings(
    ranked_ids: list[str], relevance: dict[str, int], k: int = 5
) -> dict[str, float | int]:
    relevant = {candidate for candidate, gain in relevance.items() if gain > 0}
    return {
        "k": k,
        "precision_at_k": round(precision_at_k(ranked_ids, relevant, k), 4),
        "ndcg_at_k": round(ndcg_at_k(ranked_ids, relevance, k), 4),
        "benchmark_candidates": len(relevance),
    }
