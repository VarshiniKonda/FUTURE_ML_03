"""Generate local download-only screening report files."""

from __future__ import annotations

import io
import textwrap

from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from .ranking import rankings_to_csv


def _pdf_literal(value: str) -> bytes:
    safe = value.encode("cp1252", errors="replace").decode("cp1252")
    escaped = safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return escaped.encode("cp1252")


def candidate_report_pdf(candidate: dict, job_title: str) -> bytes:
    """Render a concise, selectable-text PDF using the existing pypdf dependency."""
    result = candidate.get("screening_result", candidate)
    sections = candidate.get("sections", {})
    lines = [
        "TalentIQ Candidate Screening Report",
        f"Job: {job_title}",
        f"Candidate: {candidate.get('name') or 'Not Found'}",
        f"Candidate ID: {candidate.get('candidate_id', 'Not Found')}",
        f"Resume: {candidate.get('filename', 'Not Found')}",
        f"Match score: {result.get('overall_score', candidate.get('score', 0)):.2f} / 100",
        f"Fit category: {candidate.get('fit_category', 'Not assessed')}",
        f"Applied: {candidate.get('applied_at', 'Not recorded')}",
        f"Application status: {candidate.get('status', 'Not specified')}",
        "",
        "Matched required skills: "
        + (", ".join(result.get("matched_required_skills", [])) or "None detected"),
        "Missing required skills: "
        + (", ".join(result.get("missing_required_skills", [])) or "None"),
        "Matched preferred skills: "
        + (", ".join(result.get("matched_preferred_skills", [])) or "None detected"),
        "",
        "Matching explanation:",
        result.get("matching_explanation", "Not available."),
        "",
        "Education:",
        sections.get("education") or "Not Found",
        "",
        "Work experience:",
        sections.get("experience") or "Not Found",
        "",
        "Projects:",
        sections.get("projects") or "Not Found",
        "",
        "Certifications:",
        sections.get("certifications") or "Not Found",
        "",
        "Disclaimer: This is an estimated job-description alignment score, not a hiring decision.",
    ]
    wrapped = []
    for line in lines:
        wrapped.extend(textwrap.wrap(line, width=88) or [""])

    writer = PdfWriter()
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font)
    page_lines = 48
    for offset in range(0, len(wrapped), page_lines):
        page = writer.add_blank_page(width=612, height=792)
        page[NameObject("/Resources")] = DictionaryObject(
            {
                NameObject("/Font"): DictionaryObject(
                    {NameObject("/F1"): font_ref}
                )
            }
        )
        content = bytearray(b"BT /F1 10 Tf 48 752 Td ")
        for index, line in enumerate(wrapped[offset : offset + page_lines]):
            if index:
                content.extend(b"0 -14 Td ")
            content.extend(b"(")
            content.extend(_pdf_literal(line))
            content.extend(b") Tj ")
        content.extend(b"ET")
        stream = DecodedStreamObject()
        stream.set_data(bytes(content))
        page[NameObject("/Contents")] = writer._add_object(stream)

    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def screening_report_pdf(candidates: list[dict], job_title: str) -> bytes:
    """Combine candidate reports into a single screening PDF for download."""
    if not candidates:
        raise ValueError("At least one candidate is required for a screening report.")
    writer = PdfWriter()
    for candidate in candidates:
        report = PdfReader(io.BytesIO(candidate_report_pdf(candidate, job_title)))
        for page in report.pages:
            writer.add_page(page)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


__all__ = ["candidate_report_pdf", "rankings_to_csv", "screening_report_pdf"]
