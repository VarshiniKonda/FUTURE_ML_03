from __future__ import annotations

import os
import io
from pathlib import Path

from pypdf import PdfReader
from streamlit.testing.v1 import AppTest

from src.resume_screening.filtering import filter_applications
from src.resume_screening.ranking import rankings_to_csv
from src.resume_screening.recruitment_store import RecruitmentStore
from src.resume_screening.reporting import candidate_report_pdf, screening_report_pdf


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"

RESUME_ONE = b"""Riley Hart
riley.hart@example.test
+1 415 555 0198

Education
MSc Applied Data Science, North Valley University

Experience
4 years of experience building Python data products and SQL reporting.

Projects
Forecasting dashboard using Pandas and Matplotlib.

Certifications
AWS Certified Cloud Practitioner

Skills
Python, SQL, Pandas, AWS
"""

RESUME_TWO = b"""Taylor Morgan
taylor.morgan@example.test

Education
BSc Information Systems

Experience
2 years of experience developing Python APIs.

Projects
Inventory service built with Flask.

Skills
Python, Flask, REST API, Git
"""


def _app(tmp_path: Path) -> AppTest:
    os.environ["TALENTIQ_DB_PATH"] = str(tmp_path / "talentiq-test.sqlite3")
    app = AppTest.from_file(str(APP_PATH)).run(timeout=120)
    assert not app.exception
    return app


def _screen(app: AppTest, resumes: list[tuple[str, bytes, str]]) -> AppTest:
    role = app.selectbox(key="selected_job_label")
    junior_role = next(option for option in role.options if "Junior Machine Learning Analyst" in option)
    role.set_value(junior_role).run(timeout=120)
    app.get("file_uploader")[0].set_value(resumes).run(timeout=120)
    app.button(key="run_screening").click().run(timeout=120)
    assert not app.exception
    return app


def _resume_result(name: str, candidate_id: str = "CAND-001") -> dict:
    return {
        "application_id": "APP-001",
        "candidate_id": candidate_id,
        "name": name,
        "filename": "resume.txt",
        "overall_score": 82.5,
        "matched_required_skills": ["Python"],
        "matched_preferred_skills": ["Git"],
        "missing_required_skills": ["SQL"],
        "missing_preferred_skills": [],
        "matching_explanation": "Required skills: 1/2 matched.",
        "sections": {"education": "BSc Computing"},
        "status": "Received",
    }


def test_multiple_uploaded_resumes_are_screened_and_never_blend_with_demo(tmp_path):
    app = _app(tmp_path)
    _screen(
        app,
        [
            ("resume.txt", RESUME_ONE, "text/plain"),
            ("resume.txt", RESUME_TWO, "text/plain"),
        ],
    )

    results = app.session_state["uploaded_results"]
    assert app.session_state["demo_mode"] is False
    assert len(results) == 2
    assert {row["name"] for row in results} == {"Riley Hart", "Taylor Morgan"}
    assert len({row["candidate_id"] for row in results}) == 2
    assert all(row["filename"] == "resume.txt" for row in results)
    assert all(row["job_title"] == "Junior Machine Learning Analyst" for row in results)
    riley = next(row for row in results if row["name"] == "Riley Hart")
    assert riley["email"] == "riley.hart@example.test"
    assert "Python" in riley["skills"]
    assert "Forecasting dashboard" in riley["sections"]["projects"]
    assert riley["matched_required_skills"]
    assert riley["overall_score"] > 0
    assert "Avery Chen" not in repr(results)

    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["Total unique resumes"] == "2"
    assert metrics["Total unique candidates"] == "2"
    assert metrics["Total jobs"] == "3"
    assert metrics["Open jobs"] == "3"
    assert metrics["Total applications"] == "2"
    assert metrics["Pending applications"] == "2"
    by_job = next(
        frame.value
        for frame in app.dataframe
        if {"Candidate", "Resume", "Match", "Applied", "Status"}.issubset(frame.value.columns)
    )
    assert set(by_job["Candidate"]) == {"Riley Hart", "Taylor Morgan"}
    assert set(by_job["Resume"]) == {"resume.txt"}
    assert by_job["Match"].str.endswith("%").all()
    assert by_job["Applied"].notna().all()

    comparison = app.multiselect(key="candidate_compare")
    comparison.set_value(comparison.options).run(timeout=120)
    assert not app.exception
    assert any(
        "Required gaps" in frame.value.columns
        for frame in app.dataframe
    )

    app.text_input(key="candidate_search").set_value("Riley Hart").run(timeout=120)
    ranking = next(
        frame.value
        for frame in app.dataframe
        if "Rank" in frame.value.columns and "Candidate" in frame.value.columns
    )
    assert ranking["Candidate"].tolist() == ["Riley Hart"]
    shortlist = next(
        button for button in app.button if button.key.startswith("shortlist_")
    )
    shortlist.click().run(timeout=120)
    assert not app.exception
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["Shortlisted candidates"] == "1"
    assert metrics["Pending applications"] == "1"
    assert any(row["shortlisted"] for row in app.session_state["uploaded_results"])

    # App reruns preserve the session state and the locally persisted profiles.
    app.run(timeout=120)
    assert not app.exception
    assert len(app.session_state["uploaded_results"]) == 2
    assert any("Riley Hart" in frame.value.to_string() for frame in app.dataframe)
    assert len(app.get("download_button")) >= 2
    csv_text = rankings_to_csv(results).decode("utf-8")
    assert "Riley Hart" in csv_text and "Taylor Morgan" in csv_text


def test_parse_failure_is_reported_without_demo_fallback(tmp_path):
    app = _app(tmp_path)
    _screen(app, [("empty.txt", b"", "text/plain")])

    assert app.session_state["demo_mode"] is False
    assert app.session_state["uploaded_results"] == []
    assert app.session_state["upload_errors"]
    assert "empty" in app.session_state["upload_errors"][0].lower()
    assert not any("Avery Chen" in frame.value.to_string() for frame in app.dataframe)


def test_custom_job_can_be_created_and_used_to_screen_resumes(tmp_path):
    app = _app(tmp_path)
    app.radio(key="job_selection_mode").set_value("Create a custom job").run(timeout=120)
    app.text_input(key="custom_job_title").set_value("ML Platform Associate").run(timeout=120)
    app.text_area(key="job_description_input").set_value(
        "Build machine learning systems.\n"
        "Required Skills:\nPython, SQL\n"
        "Preferred Skills:\nDocker\n"
        "Minimum 1 years of experience"
    ).run(timeout=120)
    app.get("file_uploader")[0].set_value(
        [
            (
                "jordan.txt",
                b"Jordan Rivera\njordan.rivera@example.test\nSkills\nPython, SQL, Docker",
                "text/plain",
            )
        ]
    ).run(timeout=120)
    app.button(key="run_screening").click().run(timeout=120)

    assert not app.exception
    result = app.session_state["uploaded_results"][0]
    assert result["name"] == "Jordan Rivera"
    assert result["job_title"] == "ML Platform Associate"
    assert result["overall_score"] > 0


def test_persisted_applications_and_history_reappear_in_a_new_streamlit_session(tmp_path):
    app = _app(tmp_path)
    _screen(app, [("resume.txt", RESUME_ONE, "text/plain")])

    restarted_session = AppTest.from_file(str(APP_PATH)).run(timeout=120)
    assert not restarted_session.exception
    assert len(restarted_session.session_state["uploaded_results"]) == 1
    assert restarted_session.session_state["uploaded_results"][0]["name"] == "Riley Hart"
    metrics = {metric.label: metric.value for metric in restarted_session.metric}
    assert metrics["Total unique resumes"] == "1"
    assert metrics["Total unique candidates"] == "1"
    assert metrics["Total applications"] == "1"
    by_job = next(
        frame.value
        for frame in restarted_session.dataframe
        if {"Candidate", "Resume", "Match", "Applied", "Status"}.issubset(frame.value.columns)
    )
    assert by_job["Candidate"].tolist() == ["Riley Hart"]
    assert by_job["Resume"].tolist() == ["resume.txt"]
    history = next(
        frame.value
        for frame in restarted_session.dataframe
        if "Activity" in frame.value.columns
    )
    assert "Screening run completed" in history["Activity"].tolist()


def test_demo_candidates_are_only_visible_after_explicit_toggle(tmp_path):
    app = _app(tmp_path)
    assert app.session_state["demo_mode"] is False
    assert not any("Avery Chen" in frame.value.to_string() for frame in app.dataframe)

    app.get("toggle")[0].set_value(True).run(timeout=120)
    assert not app.exception
    assert app.session_state["demo_mode"] is True
    assert any("Avery Chen" in frame.value.to_string() for frame in app.dataframe)
    assert not app.session_state["uploaded_results"]
    job_filter = app.selectbox(key="candidate_job_filter")
    web_job = next(
        option for option in job_filter.options
        if "Web Application Developer" in option
    )
    job_filter.set_value(web_job).run(timeout=120)
    ranked = next(
        frame.value
        for frame in app.dataframe
        if "Rank" in frame.value.columns and "Role" in frame.value.columns
    )
    assert set(ranked["Role"]) == {"Web Application Developer"}

    app.get("toggle")[0].set_value(False).run(timeout=120)
    assert not app.exception
    assert app.session_state["demo_mode"] is False
    assert not any("Avery Chen" in frame.value.to_string() for frame in app.dataframe)


def test_clear_uploaded_resumes_removes_persisted_profiles_and_session_results(tmp_path):
    app = _app(tmp_path)
    _screen(app, [("resume.txt", RESUME_ONE, "text/plain")])
    assert app.session_state["uploaded_results"]

    app.button(key="clear_uploaded_resumes").click().run(timeout=120)
    assert not app.exception
    assert app.session_state["uploaded_results"] == []
    assert app.session_state["demo_mode"] is False
    store = RecruitmentStore(tmp_path / "talentiq-test.sqlite3")
    assert store.summary()["total_candidates"] == 0
    assert store.list_applications() == []
    store.close()


def test_candidate_store_persists_application_metadata_without_raw_resume_text(tmp_path):
    path = tmp_path / "persist.sqlite3"
    store = RecruitmentStore(path)
    job_id = store.create_job(
        {
            "title": "Data Analyst",
            "description": "Analyze data with Python and SQL.",
            "required_skills": ["Python", "SQL"],
        }
    )
    saved = store.save_application(
        candidate={"name": "Riley Hart", "email": "riley@example.test"},
        job_id=job_id,
        resume={
            "filename": "resume.txt",
            "skills": ["Python"],
            "sections": {"education": "BSc Computing"},
            "experience_years": 2,
            "quality_checks": {},
            "raw_text": "PRIVATE-BODY-SHOULD-NOT-PERSIST",
        },
        result={
            "overall_score": 75.0,
            "candidate_id": "temporary-id",
            "matching_explanation": "Role alignment evidence.",
            "missing_required_skills": ["SQL"],
        },
    )
    record = store.list_applications(job_id=job_id)[0]
    assert record["candidate_id"] == saved["candidate_id"]
    assert record["screening_result"]["candidate_id"] == saved["candidate_id"]
    assert record["name"] == "Riley Hart"
    store.close()

    persisted_bytes = path.read_bytes()
    assert b"Role alignment evidence." in persisted_bytes
    assert b"PRIVATE-BODY-SHOULD-NOT-PERSIST" not in persisted_bytes

    reopened = RecruitmentStore(path)
    assert reopened.summary()["total_candidates"] == 1
    reopened.update_application_status(saved["application_id"], "Shortlisted")
    record = reopened.list_applications(job_id=job_id)[0]
    assert record["status"] == "Shortlisted"
    assert record["shortlisted"] is True
    reopened.close()


def test_shortlisting_filters_and_pdf_reports_are_consistent():
    rows = [_resume_result("Riley Hart"), _resume_result("Taylor Morgan", "CAND-002")]
    rows[0]["overall_score"] = 91
    rows[0]["skills"] = ["Python", "SQL"]
    rows[1]["overall_score"] = 62
    rows[1]["skills"] = ["Python"]
    filtered = filter_applications(
        rows,
        minimum_score=70,
        skills=["Python", "SQL"],
        sort_by="score",
    )
    assert [row["name"] for row in filtered] == ["Riley Hart"]

    individual = candidate_report_pdf(filtered[0], "Data Analyst")
    combined = screening_report_pdf(filtered, "Data Analyst")
    assert individual.startswith(b"%PDF")
    assert combined.startswith(b"%PDF")
    assert len(PdfReader(io.BytesIO(combined)).pages) >= 1


def test_filter_skips_stale_scores_instead_of_failing():
    rows = [
        {**_resume_result("Riley Hart"), "overall_score": None, "needs_rescreening": True},
        {**_resume_result("Taylor Morgan", "CAND-002"), "overall_score": 80},
    ]
    assert [row["name"] for row in filter_applications(rows)] == ["Taylor Morgan"]
