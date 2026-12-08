from __future__ import annotations

import io

import pytest
from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from src.resume_screening.evaluation import evaluate_rankings
from src.resume_screening.job_description import parse_job_description
from src.resume_screening.matching import match_candidate
from src.resume_screening.parsing import ResumeParseError, parse_resume
from src.resume_screening.ranking import rank_candidates, rankings_to_csv
from src.resume_screening.skills import extract_skills


SAMPLE_TEXT = (
    "Avery Chen\navery@example.test\n+1 (555) 234-5678\n"
    "Education\nBSc Computer Science\n"
    "Experience\n3 years of experience building Python data tools.\n"
    "Skills\nPython, Pandas, Scikit-learn, SQL"
)


def make_docx(text: str = SAMPLE_TEXT) -> bytes:
    document = Document()
    for line in text.splitlines():
        document.add_paragraph(line)
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def make_pdf(text: str = "Avery Chen") -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
         NameObject("/BaseFont"): NameObject("/Helvetica")}
    )
    resources = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
    )
    page[NameObject("/Resources")] = resources
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def test_txt_parsing_extracts_display_fields_and_sections():
    profile = parse_resume("resume.txt", SAMPLE_TEXT.encode())
    assert profile.name == "Avery Chen"
    assert profile.email == "avery@example.test"
    assert profile.phone
    assert profile.experience_years == 3
    assert "BSc Computer Science" in profile.sections["education"]
    assert "Python" in profile.skills


def test_docx_parsing_extracts_text():
    profile = parse_resume("resume.docx", make_docx())
    assert profile.name == "Avery Chen"
    assert "Scikit-learn" in profile.skills


def test_pdf_parsing_extracts_selectable_text():
    profile = parse_resume("resume.pdf", make_pdf())
    assert "Avery Chen" in profile.text


@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("empty.txt", b"", "empty"),
        ("bad.txt", b"\xff", "UTF-8"),
        ("resume.rtf", b"data", "Unsupported"),
        ("bad.pdf", b"not a pdf", "corrupted"),
        ("scanned.pdf", make_pdf(""), "No selectable text"),
        ("bad.docx", b"not a docx", "corrupted"),
    ],
)
def test_parse_errors_are_clear(name, data, message):
    with pytest.raises(ResumeParseError, match=message):
        parse_resume(name, data)


def test_skill_aliases_and_word_boundaries():
    skills = extract_skills("Sklearn, postgres, powerbi, PyTorch; JavaScript. Not JavaBeans.")
    assert skills == ["Scikit-learn", "PostgreSQL", "Power BI", "PyTorch", "JavaScript"]
    assert extract_skills("C++ and C programming") == ["C++", "C"]
    assert extract_skills("Python Name\npython@example.test\nJava developer", ["Python Name"]) == ["Java"]


def test_job_skill_extraction_and_manual_override():
    job = parse_job_description(
        "Required Skills:\nPython, SQL\nPreferred Skills:\nDocker\nAt least 2 years of experience"
    )
    assert job.required_skills == ["Python", "SQL"]
    assert job.preferred_skills == ["Docker"]
    assert job.minimum_experience_years == 2
    overridden = parse_job_description("Python", ["Python"], [])
    assert overridden.required_skills == ["Python"]


def test_matching_score_missing_skills_and_sensitive_fields_not_used():
    job = parse_job_description(
        "Build with Python and SQL", ["Python", "SQL"], ["Docker"]
    )
    result = match_candidate(
        "C-1", "Avery Chen\navery@example.test\n+1 (555) 234-5678\nPython developer",
        ["Python"], job, excluded_terms=["Avery Chen"],
    )
    assert result["missing_required_skills"] == ["SQL"]
    assert result["missing_preferred_skills"] == ["Docker"]
    assert result["overall_score"] < 100
    with_other_name = match_candidate(
        "C-1", "Jordan Lee\njordan@example.test\n+1 (555) 987-1234\nPython developer",
        ["Python"], job, excluded_terms=["Jordan Lee"],
    )
    assert result["overall_score"] == with_other_name["overall_score"]
    assert result["text_similarity"] == with_other_name["text_similarity"]


def test_empty_resume_and_empty_jd_are_safe():
    job = parse_job_description("")
    result = match_candidate("C-1", "", [], job)
    assert result["overall_score"] == 0
    assert result["missing_required_skills"] == []


def test_empty_skill_lists_renormalize_to_text_score():
    job = parse_job_description("Python data analysis", [], [])
    result = match_candidate("C-1", "Python data analysis", [], job)
    assert result["overall_score"] == 100


def test_ranking_ties_are_stable():
    results = [
        {"candidate_id": "C-2", "overall_score": 80},
        {"candidate_id": "C-1", "overall_score": 80},
        {"candidate_id": "C-3", "overall_score": 70},
    ]
    assert [row["candidate_id"] for row in rank_candidates(results)] == ["C-1", "C-2", "C-3"]


def test_csv_export_contains_ranked_rows():
    csv = rankings_to_csv(
        [
            {"candidate_id": "C-2", "overall_score": 70, "matched_required_skills": [],
             "matched_preferred_skills": [], "missing_required_skills": ["Python"],
             "missing_preferred_skills": [], "matching_explanation": "Gap"},
            {"candidate_id": "C-1", "overall_score": 90, "matched_required_skills": ["Python"],
             "matched_preferred_skills": [], "missing_required_skills": [],
             "missing_preferred_skills": [], "matching_explanation": "Match"},
        ]
    ).decode()
    assert "C-1" in csv.splitlines()[1]
    assert "rank,candidate_id" in csv


def test_ranking_metrics_are_reproducible():
    assert evaluate_rankings(["a", "b", "c"], {"a": 3, "c": 1}, 2) == {
        "k": 2, "precision_at_k": 0.5, "ndcg_at_k": 0.9173, "benchmark_candidates": 2
    }
