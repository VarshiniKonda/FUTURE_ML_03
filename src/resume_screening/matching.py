"""Transparent weighted candidate matching using skills and TF-IDF similarity."""

from __future__ import annotations

import re
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .job_description import JobProfile
from .skills import canonicalize_skills


@dataclass(frozen=True)
class MatchingWeights:
    required: float = 0.60
    preferred: float = 0.20
    text_similarity: float = 0.20

    def __post_init__(self) -> None:
        values = (self.required, self.preferred, self.text_similarity)
        if any(value < 0 for value in values) or sum(values) <= 0:
            raise ValueError("Matching weights must be non-negative with a positive total.")


def _coverage(found: set[str], target: list[str]) -> float | None:
    if not target:
        return None
    return len(found.intersection(target)) / len(target)


def _text_similarity(resume_text: str, job_text: str) -> float:
    if not resume_text.strip() or not job_text.strip():
        return 0.0
    try:
        matrix = TfidfVectorizer(stop_words="english").fit_transform([resume_text, job_text])
    except ValueError as exc:
        if "empty vocabulary" in str(exc):
            return 0.0
        raise
    return float(cosine_similarity(matrix[0:1], matrix[1:2])[0, 0])


def _scoring_text(resume_text: str, excluded_terms: list[str] | None) -> str:
    text = re.sub(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", " ", resume_text, flags=re.I)
    text = re.sub(
        r"(?<!\w)(?:\+\d{1,3}[\s().-]*)?(?:\(?\d{2,4}\)?[\s.-]*){2,4}\d{2,4}(?!\w)",
        " ",
        text,
    )
    for term in excluded_terms or []:
        if term and term.strip():
            text = re.sub(re.escape(term.strip()), " ", text, flags=re.I)
    sensitive_labels = (
        r"age|date of birth|gender|sex|caste|religion|nationality|"
        r"race|ethnicity|marital status|photograph|photo"
    )
    text = "\n".join(
        line for line in text.splitlines()
        if not re.search(rf"\b(?:{sensitive_labels})\b", line, re.I)
    )
    return text


def match_candidate(
    candidate_id: str,
    resume_text: str,
    candidate_skills: list[str],
    job: JobProfile,
    experience_years: float | None = None,
    weights: MatchingWeights = MatchingWeights(),
    *,
    excluded_terms: list[str] | None = None,
) -> dict:
    required = canonicalize_skills(job.required_skills)
    preferred = canonicalize_skills(job.preferred_skills)
    found = set(canonicalize_skills(candidate_skills))
    req_coverage = _coverage(found, required)
    pref_coverage = _coverage(found, preferred)
    similarity = _text_similarity(_scoring_text(resume_text, excluded_terms), job.text)

    active = []
    if req_coverage is not None:
        active.append((weights.required, req_coverage))
    if pref_coverage is not None:
        active.append((weights.preferred, pref_coverage))
    active.append((weights.text_similarity, similarity))
    weight_total = sum(weight for weight, _ in active)
    score = 100 * sum(weight * value for weight, value in active) / weight_total

    missing_required = [skill for skill in required if skill not in found]
    missing_preferred = [skill for skill in preferred if skill not in found]
    matched_required = [skill for skill in required if skill in found]
    matched_preferred = [skill for skill in preferred if skill in found]
    explanations = [
        f"Required skills: {len(matched_required)}/{len(required)} matched."
        if required else "No required skills were specified."
    ]
    explanations.append(
        f"Preferred skills: {len(matched_preferred)}/{len(preferred)} matched."
        if preferred else "No preferred skills were specified."
    )
    explanations.append(f"TF-IDF text similarity: {similarity * 100:.1f}%.")
    if job.minimum_experience_years is not None:
        if experience_years is None:
            explanations.append(
                f"Minimum experience is {job.minimum_experience_years:g} years; "
                "resume experience was not detected."
            )
        else:
            explanations.append(
                f"Experience: {experience_years:g} years versus "
                f"{job.minimum_experience_years:g} years minimum."
            )
    return {
        "candidate_id": candidate_id,
        "overall_score": round(score, 2),
        "required_coverage": req_coverage,
        "preferred_coverage": pref_coverage,
        "text_similarity": round(similarity, 6),
        "matched_required_skills": matched_required,
        "matched_preferred_skills": matched_preferred,
        "missing_required_skills": missing_required,
        "missing_preferred_skills": missing_preferred,
        "matching_explanation": " ".join(explanations),
    }
