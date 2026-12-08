"""Job description parsing and required/preferred skill inference."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .skills import extract_skills


@dataclass(frozen=True)
class JobProfile:
    text: str
    required_skills: list[str]
    preferred_skills: list[str]
    minimum_experience_years: float | None = None


def parse_job_description(
    text: str,
    required_skills: list[str] | None = None,
    preferred_skills: list[str] | None = None,
    minimum_experience_years: float | None = None,
) -> JobProfile:
    """Infer skills from labeled JD sections and preserve recruiter overrides."""
    text = text or ""
    required = list(required_skills or [])
    preferred = list(preferred_skills or [])
    if required_skills is None or preferred_skills is None:
        required_section: list[str] = []
        preferred_section: list[str] = []
        mode: str | None = None
        for line in text.splitlines():
            label = line.strip().lower().rstrip(":")
            if re.match(r"^(required|must[- ]have|minimum) skills?$", label):
                mode = "required"
                continue
            if re.match(r"^(preferred|nice[- ]to[- ]have|bonus) skills?$", label):
                mode = "preferred"
                continue
            (required_section if mode == "required" else preferred_section if mode == "preferred" else []).append(line)
        all_found = extract_skills(text)
        if required_skills is None:
            required = extract_skills("\n".join(required_section)) or all_found
        if preferred_skills is None:
            preferred = extract_skills("\n".join(preferred_section))
            if not preferred_section and not required_section:
                preferred = []
    required = list(dict.fromkeys(required))
    preferred = [skill for skill in dict.fromkeys(preferred) if skill not in required]
    if minimum_experience_years is None:
        match = re.search(
            r"\b(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:professional\s+)?experience\b",
            text,
            re.I,
        )
        minimum_experience_years = float(match.group(1)) if match else None
    return JobProfile(text, required, preferred, minimum_experience_years)
