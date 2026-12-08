"""Stable ranking and tabular export of candidate match results."""

from __future__ import annotations

import pandas as pd


def rank_candidates(results: list[dict]) -> list[dict]:
    """Sort by score descending, then candidate ID ascending for deterministic ties."""
    return sorted(results, key=lambda result: (-result["overall_score"], result["candidate_id"]))


def rankings_to_csv(results: list[dict]) -> bytes:
    """Serialize rankings for download without persisting candidate data."""
    columns = [
        "rank",
        "candidate_id",
        "candidate_name",
        "filename",
        "job_title",
        "overall_score",
        "applied_at",
        "status",
        "shortlisted",
        "matched_required_skills",
        "matched_preferred_skills",
        "missing_required_skills",
        "missing_preferred_skills",
        "matching_explanation",
    ]
    rows = []
    for rank, result in enumerate(rank_candidates(results), start=1):
        rows.append(
            {
                **result,
                "rank": rank,
                "candidate_name": result.get("name") or "Not detected",
                "filename": result.get("filename", ""),
                **{
                    key: "; ".join(result[key])
                    for key in (
                        "matched_required_skills",
                        "matched_preferred_skills",
                        "missing_required_skills",
                        "missing_preferred_skills",
                    )
                },
            }
        )
    return pd.DataFrame(rows, columns=columns).to_csv(index=False).encode("utf-8")
