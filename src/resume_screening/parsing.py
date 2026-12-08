"""Extract resume text and display-only profile fields from local file bytes."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from pypdf import PdfReader

from .skills import extract_skills


class ResumeParseError(ValueError):
    """A clear, user-facing resume parsing error."""


@dataclass(frozen=True)
class ResumeProfile:
    filename: str
    text: str
    normalized_text: str
    name: str | None
    email: str | None
    phone: str | None
    experience_years: float | None
    sections: dict[str, str]
    skills: list[str]


SECTION_NAMES = {
    "education": ("education", "academic background", "qualifications"),
    "experience": (
        "experience",
        "work experience",
        "professional experience",
        "employment",
        "work history",
        "professional history",
    ),
    "skills": ("skills", "technical skills", "key skills", "core competencies"),
    "projects": ("projects", "project experience", "selected projects"),
    "certifications": ("certifications", "certificates", "licenses", "licenses and certifications"),
    "internships": ("internships", "internship", "internship experience"),
}
_EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
_PHONE_RE = re.compile(r"(?<!\w)(?:\+\d{1,3}[\s().-]*)?(?:\(?\d{2,4}\)?[\s.-]*){2,4}\d{2,4}(?!\w)")
_EXPERIENCE_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:professional\s+)?experience\b",
    re.I,
)
_NON_NAME_HEADINGS = {
    "education",
    "experience",
    "work experience",
    "professional experience",
    "employment",
    "work history",
    "professional history",
    "skills",
    "technical skills",
    "key skills",
    "core competencies",
    "projects",
    "project experience",
    "selected projects",
    "certifications",
    "certificates",
    "licenses",
    "licenses and certifications",
    "internships",
    "internship",
    "internship experience",
    "summary",
    "professional summary",
    "profile",
    "objective",
    "career objective",
}


def normalize_text(text: str) -> str:
    """Normalize whitespace and non-printing characters without losing section text."""
    text = text.replace("\x00", " ").replace("\u00a0", " ")
    return re.sub(r"[ \t]+", " ", re.sub(r"\r\n?", "\n", text)).strip()


def _extract_text(raw: bytes, suffix: str) -> str:
    if suffix == ".txt":
        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ResumeParseError("The TXT file is not valid UTF-8 text.") from exc
    if suffix == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(raw), strict=True)
            if reader.is_encrypted:
                raise ResumeParseError("This PDF is password-protected and cannot be read.")
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except ResumeParseError:
            raise
        except Exception as exc:
            raise ResumeParseError("The PDF is corrupted or could not be read.") from exc
    if suffix == ".docx":
        try:
            document = Document(io.BytesIO(raw))
            paragraphs = [paragraph.text for paragraph in document.paragraphs]
            for table in document.tables:
                paragraphs.extend(cell.text for row in table.rows for cell in row.cells)
            return "\n".join(paragraphs)
        except Exception as exc:
            raise ResumeParseError("The DOCX file is corrupted or could not be read.") from exc
    raise ResumeParseError("Unsupported file type. Upload a PDF, DOCX, or TXT resume.")


def _identify_sections(text: str) -> dict[str, str]:
    lines = text.splitlines()
    found: dict[str, list[str]] = {}
    active: str | None = None
    aliases = {
        alias: section
        for section, names in SECTION_NAMES.items()
        for alias in names
    }
    for line in lines:
        heading = re.sub(r"[^a-z ]", "", line.lower()).strip()
        heading = re.sub(r"\s+", " ", heading)
        if heading in aliases:
            active = aliases[heading]
            found.setdefault(active, [])
        elif active:
            found[active].append(line)
    return {key: normalize_text("\n".join(value)) for key, value in found.items()}


def parse_resume(filename: str, raw: bytes) -> ResumeProfile:
    """Parse PDF, DOCX, or TXT bytes without writing candidate data to disk."""
    suffix = Path(filename).suffix.lower()
    if not raw:
        raise ResumeParseError("The uploaded file is empty.")
    text = normalize_text(_extract_text(raw, suffix))
    if not text:
        if suffix == ".pdf":
            raise ResumeParseError(
                "No selectable text was found. This may be a scanned PDF; OCR is not enabled."
            )
        raise ResumeParseError("No readable text was found in the uploaded file.")

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    name = None
    for line in lines[:8]:
        heading = re.sub(r"\s+", " ", line.casefold().strip().rstrip(":"))
        if heading in _NON_NAME_HEADINGS:
            break
        name_match = re.match(r"^(?:candidate\s+)?name\s*:\s*(.+)$", line, re.I)
        if name_match:
            candidate_name = name_match.group(1).strip()
            if (
                len(candidate_name) <= 80
                and re.fullmatch(r"[A-Za-z][A-Za-z .'-]+", candidate_name)
            ):
                name = candidate_name
                break
    for line in lines[:5]:
        if name:
            break
        heading = re.sub(r"\s+", " ", line.casefold().strip().rstrip(":"))
        if heading in _NON_NAME_HEADINGS:
            break
        if not _EMAIL_RE.search(line) and not _PHONE_RE.search(line) and len(line) <= 80:
            if re.fullmatch(r"[A-Za-z][A-Za-z .'-]+", line):
                name = line.strip()
                break

    experience = _EXPERIENCE_RE.search(text)
    email_match = _EMAIL_RE.search(text)
    phone_match = _PHONE_RE.search(text)
    skills = extract_skills(
        text,
        excluded_terms=[
            name,
            email_match.group(0) if email_match else None,
            phone_match.group(0) if phone_match else None,
        ],
    )
    return ResumeProfile(
        filename=Path(filename).name,
        text=text,
        normalized_text=text.lower(),
        name=name,
        email=email_match.group(0) if email_match else None,
        phone=phone_match.group(0) if phone_match else None,
        experience_years=float(experience.group(1)) if experience else None,
        sections=_identify_sections(text),
        skills=skills,
    )
