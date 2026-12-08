from __future__ import annotations

import io
import sqlite3
from pathlib import Path

import pytest
from pypdf import PdfReader

from src.resume_screening.ranking import rankings_to_csv
from src.resume_screening.recruitment_store import RecruitmentStore
from src.resume_screening.reporting import candidate_report_pdf, screening_report_pdf


def _job(store: RecruitmentStore, title: str, status: str = "Open") -> str:
    return store.create_job(
        {
            "title": title,
            "description": f"Build data systems for {title}.",
            "required_skills": ["Python", "SQL"],
            "status": status,
        }
    )


def _save(
    store: RecruitmentStore,
    job_id: str,
    email: str,
    score: float,
    resume_hash: str,
    *,
    applied_at: str = "2026-01-03T10:00:00+00:00",
) -> dict:
    return store.save_application(
        candidate={
            "name": email.split("@", 1)[0].replace(".", " ").title(),
            "email": email,
            "phone": "+1 555 0100",
        },
        job_id=job_id,
        resume={
            "filename": "resume.txt",
            "content_hash": resume_hash,
            "skills": ["Python"],
            "sections": {"experience": "Synthetic experience"},
            "experience_years": 2,
            "quality_checks": {},
        },
        result={
            "overall_score": score,
            "candidate_id": "temporary",
            "matched_required_skills": ["Python"],
            "matched_preferred_skills": [],
            "missing_required_skills": ["SQL"],
            "missing_preferred_skills": [],
            "matching_explanation": "Synthetic audit result.",
        },
        applied_at=applied_at,
    )


def test_summary_counts_unique_entities_and_job_specific_applications(tmp_path):
    store = RecruitmentStore(tmp_path / "summary.sqlite3")
    first_job = _job(store, "ML Analyst")
    second_job = _job(store, "Data Engineer")

    first_candidate_job_one = _save(
        store, first_job, "riley@example.test", 81, "riley-content"
    )
    first_candidate_job_two = _save(
        store, second_job, "riley@example.test", 57, "riley-content"
    )
    second_candidate_job_one = _save(
        store, first_job, "jordan@example.test", 75, "jordan-content"
    )
    second_candidate_job_two = _save(
        store, second_job, "jordan@example.test", 68, "jordan-content"
    )

    assert first_candidate_job_one["candidate_id"] == first_candidate_job_two["candidate_id"]
    assert second_candidate_job_one["candidate_id"] == second_candidate_job_two["candidate_id"]
    assert store.list_applications(job_id=first_job)[0]["score"] in (81, 75)
    scores = {
        row["job_id"]: row["score"]
        for row in store.list_applications()
        if row["candidate_id"] == first_candidate_job_one["candidate_id"]
    }
    assert scores == {first_job: 81, second_job: 57}
    assert len(store.list_applications(job_id=first_job)) == 2
    assert len(store.list_applications(job_id=second_job)) == 2

    store.set_shortlisted(first_candidate_job_one["application_id"], True)
    store.set_shortlisted(first_candidate_job_two["application_id"], True)
    store.update_application_status(second_candidate_job_one["application_id"], "Under Review")
    store.update_application_status(second_candidate_job_two["application_id"], "Rejected")
    store.update_job(second_job, {"status": "Closed"})

    assert store.summary() == {
        "total_resumes": 2,
        "total_candidates": 2,
        "total_jobs": 2,
        "open_jobs": 1,
        "closed_jobs": 1,
        "total_applications": 4,
        "shortlisted_candidates": 1,
        "pending_applications": 1,
    }
    closed_job_applications = store.list_applications(job_id=second_job)
    assert len(closed_job_applications) == 2
    assert all(row["job_status"] == "Closed" for row in closed_job_applications)
    with pytest.raises(ValueError, match="closed"):
        _save(store, second_job, "new@example.test", 20, "new-content")
    store.close()


def test_duplicate_application_is_upserted_and_resume_is_deduplicated(tmp_path):
    store = RecruitmentStore(tmp_path / "duplicates.sqlite3")
    job_id = _job(store, "Data Analyst")
    first = _save(store, job_id, "riley@example.test", 74, "same-file")
    store.set_shortlisted(first["application_id"], True)
    repeated = _save(store, job_id, "riley@example.test", 88, "same-file")

    assert repeated["application_id"] == first["application_id"]
    assert repeated["resume_id"] == first["resume_id"]
    assert repeated["created"] is False
    assert store.summary()["total_applications"] == 1
    assert store.summary()["total_resumes"] == 1
    updated = store.list_applications(job_id=job_id)[0]
    assert updated["score"] == 88
    assert updated["status"] == "Shortlisted"
    assert updated["shortlisted"] is True
    store.close()


def test_same_resume_without_contact_details_still_maps_to_one_candidate(tmp_path):
    store = RecruitmentStore(tmp_path / "anonymous.sqlite3")
    first_job = _job(store, "Role One")
    second_job = _job(store, "Role Two")
    result = {
        "overall_score": 50,
        "matched_required_skills": [],
        "matched_preferred_skills": [],
        "missing_required_skills": [],
        "missing_preferred_skills": [],
        "matching_explanation": "No contact fields were detected.",
    }
    resume = {
        "filename": "resume.txt",
        "content_hash": "same-document",
        "skills": [],
        "sections": {},
        "quality_checks": {},
    }
    first = store.save_application(
        candidate={"name": "Not Found", "email": None, "phone": None},
        job_id=first_job,
        resume=resume,
        result=result,
    )
    second = store.save_application(
        candidate={"name": "Not Found", "email": None, "phone": None},
        job_id=second_job,
        resume=resume,
        result=result,
    )
    assert first["candidate_id"] == second["candidate_id"]
    assert first["resume_id"] == second["resume_id"]
    assert store.summary()["total_candidates"] == 1
    assert store.summary()["total_resumes"] == 1
    assert store.summary()["total_applications"] == 2
    store.close()


def test_activity_history_and_application_data_survive_store_restart(tmp_path):
    path = tmp_path / "persistent.sqlite3"
    store = RecruitmentStore(path)
    job_id = _job(store, "Persistent Role")
    saved = _save(store, job_id, "casey@example.test", 62, "casey-file")
    store.update_application_status(saved["application_id"], "Under Review")
    store.set_shortlisted(saved["application_id"], True)
    store.close()

    reopened = RecruitmentStore(path)
    assert reopened.summary()["total_applications"] == 1
    assert reopened.list_applications(job_id=job_id)[0]["status"] == "Shortlisted"
    events = [row["event"] for row in reopened.list_activity()]
    assert "Job created" in events
    assert "Application added" in events
    assert "Application status changed to Under Review" in events
    assert "Candidate shortlisted" in events

    reopened.clear_screening_data()
    reopened.close()
    after_clear = RecruitmentStore(path)
    assert after_clear.summary()["total_candidates"] == 0
    assert "Uploaded candidate data cleared" in [
        row["event"] for row in after_clear.list_activity()
    ]
    after_clear.close()


def test_v1_database_migrates_to_content_hash_and_activity_history(tmp_path):
    path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.execute(
            """
            CREATE TABLE resumes (
                resume_id TEXT PRIMARY KEY,
                candidate_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                skills TEXT NOT NULL DEFAULT '[]',
                sections TEXT NOT NULL DEFAULT '{}',
                experience_years REAL,
                quality_checks TEXT NOT NULL DEFAULT '{}',
                uploaded_at TEXT NOT NULL
            )
            """
        )
        connection.execute("PRAGMA user_version = 1")

    store = RecruitmentStore(path)
    with sqlite3.connect(path) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(resumes)")}
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert "content_hash" in columns
    assert version == 2
    assert "activity_history" in tables
    store.close()


def test_csv_and_pdf_exports_exclude_email_and_phone():
    candidate = {
        "candidate_id": "CAND-123",
        "candidate_name": "Avery Example",
        "name": "Avery Example",
        "email": "avery.private@example.test",
        "phone": "+1 555 999 0101",
        "filename": "avery-resume.txt",
        "job_title": "Data Analyst",
        "overall_score": 80.0,
        "applied_at": "2026-01-03T10:00:00+00:00",
        "status": "Received",
        "shortlisted": False,
        "matched_required_skills": ["Python"],
        "matched_preferred_skills": [],
        "missing_required_skills": ["SQL"],
        "missing_preferred_skills": [],
        "matching_explanation": "Synthetic test.",
        "sections": {"experience": "Synthetic experience"},
    }
    csv = rankings_to_csv([candidate]).decode("utf-8")
    assert "avery.private@example.test" not in csv
    assert "+1 555 999 0101" not in csv
    assert "avery-resume.txt" in csv
    assert "2026-01-03" in csv

    individual_pdf = candidate_report_pdf(candidate, "Data Analyst")
    combined_pdf = screening_report_pdf([candidate], "Data Analyst")
    for data in (individual_pdf, combined_pdf):
        assert data.startswith(b"%PDF")
        extracted = "\n".join(
            page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages
        )
        assert "avery.private@example.test" not in extracted
        assert "+1 555 999 0101" not in extracted
        assert "avery-resume.txt" in extracted
