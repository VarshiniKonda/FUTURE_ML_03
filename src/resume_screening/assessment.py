"""Fit labels and non-scoring resume quality observations."""

from __future__ import annotations

from .parsing import ResumeProfile


def fit_category(score: float) -> str:
    if score >= 85:
        return "Excellent Match"
    if score >= 70:
        return "Good Match"
    if score >= 50:
        return "Moderate Match"
    return "Low Match"


def assess_resume_quality(profile: ResumeProfile) -> dict:
    """Report completeness observations without modifying a candidate's match score."""
    checks = [
        {
            "item": "Email address",
            "found": bool(profile.email),
            "suggestion": "Add a professional email address." if not profile.email else "",
        },
        {
            "item": "Phone number",
            "found": bool(profile.phone),
            "suggestion": "Add a preferred contact number." if not profile.phone else "",
        },
        {
            "item": "Education details",
            "found": bool(profile.sections.get("education")),
            "suggestion": "Add an education section if relevant to the role."
            if not profile.sections.get("education")
            else "",
        },
        {
            "item": "Skills section",
            "found": bool(profile.skills),
            "suggestion": "List relevant technical and role skills."
            if not profile.skills
            else "",
        },
        {
            "item": "Work experience details",
            "found": bool(profile.sections.get("experience")),
            "suggestion": "Describe relevant employment or internship experience."
            if not profile.sections.get("experience")
            else "",
        },
    ]
    suggestions = [check["suggestion"] for check in checks if check["suggestion"]]
    if not profile.sections.get("projects"):
        suggestions.append("Consider adding relevant projects, if available.")
    if len(profile.text.strip()) < 120:
        suggestions.append(
            "The extracted resume is brief; review the original document for omitted content."
        )
    return {
        "checks": checks,
        "suggestions": list(dict.fromkeys(suggestions)),
        "is_brief": len(profile.text.strip()) < 120,
    }


def education_alignment(education_text: str | None, requirement: str | None) -> str:
    if not requirement or not requirement.strip():
        return "No education requirement specified."
    if not education_text:
        return "Education requirement could not be assessed; details were not detected."
    terms = [term.casefold() for term in requirement.split() if len(term) > 2]
    if terms and all(term in education_text.casefold() for term in terms):
        return "The resume education section includes the stated education requirement."
    return "The resume education section does not clearly state the full requirement; recruiter review is recommended."


def improvement_suggestions(
    missing_required_skills: list[str], quality: dict | None = None
) -> list[str]:
    suggestions = []
    if missing_required_skills:
        suggestions.append(
            "Consider developing or documenting experience with: "
            + ", ".join(missing_required_skills)
            + "."
        )
    if quality:
        suggestions.extend(quality.get("suggestions", []))
    return list(dict.fromkeys(suggestions))
