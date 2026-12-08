"""Reusable candidate application filters for the recruitment dashboard."""

from __future__ import annotations

from .assessment import fit_category


def filter_applications(
    applications: list[dict],
    *,
    search: str = "",
    minimum_score: float = 0,
    fit_categories: list[str] | None = None,
    statuses: list[str] | None = None,
    skills: list[str] | None = None,
    sort_by: str = "score",
) -> list[dict]:
    query = search.casefold().strip()
    categories = set(fit_categories or [])
    selected_statuses = set(statuses or [])
    required_skills = set(skills or [])
    selected = []
    for application in applications:
        result = application.get("screening_result", application)
        raw_score = application.get(
            "overall_score",
            application.get("score", result.get("overall_score", 0)),
        )
        if raw_score is None:
            continue
        score = float(raw_score)
        category = application.get("fit_category") or fit_category(score)
        haystack = " ".join(
            str(application.get(key, ""))
            for key in ("name", "email", "filename", "job_title")
        ).casefold()
        candidate_skills = set(application.get("skills", []))
        if query and query not in haystack:
            continue
        if score < minimum_score:
            continue
        if categories and category not in categories:
            continue
        if selected_statuses and application.get("status", "Received") not in selected_statuses:
            continue
        if required_skills and not required_skills.issubset(candidate_skills):
            continue
        selected.append({**application, "overall_score": score, "fit_category": category})
    if sort_by == "date":
        return sorted(
            selected,
            key=lambda row: (row.get("applied_at", ""), row.get("candidate_id", "")),
            reverse=True,
        )
    return sorted(
        selected,
        key=lambda row: (-row["overall_score"], row.get("candidate_id", "")),
    )
