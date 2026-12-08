"""Local SQLite storage for job openings and extracted screening records."""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any

APPLICATION_STATUSES = (
    "Received",
    "Under Review",
    "Shortlisted",
    "Rejected",
    "Selected",
)
JOB_STATUSES = ("Open", "Closed")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _as_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


class RecruitmentStore:
    """Persist job and application metadata without retaining uploaded file bytes."""

    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._connection = sqlite3.connect(
            self.path,
            check_same_thread=False,
            timeout=10,
        )
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._initialize()

    def _initialize(self) -> None:
        with self._lock, self._connection:
            self._connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    department TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL,
                    required_skills TEXT NOT NULL DEFAULT '[]',
                    preferred_skills TEXT NOT NULL DEFAULT '[]',
                    minimum_experience REAL,
                    required_education TEXT NOT NULL DEFAULT '',
                    employment_type TEXT NOT NULL DEFAULT 'Full-time',
                    location TEXT NOT NULL DEFAULT 'Remote',
                    status TEXT NOT NULL DEFAULT 'Open'
                        CHECK (status IN ('Open', 'Closed')),
                    is_demo INTEGER NOT NULL DEFAULT 0,
                    posted_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS candidates (
                    candidate_id TEXT PRIMARY KEY,
                    identity_key TEXT UNIQUE,
                    name TEXT NOT NULL,
                    email TEXT,
                    phone TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS resumes (
                    resume_id TEXT PRIMARY KEY,
                    candidate_id TEXT NOT NULL REFERENCES candidates(candidate_id),
                    filename TEXT NOT NULL,
                    content_hash TEXT,
                    skills TEXT NOT NULL DEFAULT '[]',
                    sections TEXT NOT NULL DEFAULT '{}',
                    experience_years REAL,
                    quality_checks TEXT NOT NULL DEFAULT '{}',
                    uploaded_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS applications (
                    application_id TEXT PRIMARY KEY,
                    candidate_id TEXT NOT NULL REFERENCES candidates(candidate_id),
                    job_id TEXT NOT NULL REFERENCES jobs(job_id),
                    resume_id TEXT NOT NULL REFERENCES resumes(resume_id),
                    score REAL NOT NULL,
                    screening_result TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'Received'
                        CHECK (status IN ('Received', 'Under Review', 'Shortlisted', 'Rejected', 'Selected')),
                    shortlisted INTEGER NOT NULL DEFAULT 0,
                    applied_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(candidate_id, job_id)
                );
                CREATE INDEX IF NOT EXISTS idx_applications_job ON applications(job_id);
                CREATE INDEX IF NOT EXISTS idx_applications_status ON applications(status);
                CREATE TABLE IF NOT EXISTS activity_history (
                    activity_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    event TEXT NOT NULL,
                    job_id TEXT,
                    job_title TEXT NOT NULL DEFAULT '',
                    application_count INTEGER NOT NULL DEFAULT 0,
                    top_score REAL
                );
                CREATE TRIGGER IF NOT EXISTS trg_open_job_application_insert
                BEFORE INSERT ON applications
                WHEN (SELECT status FROM jobs WHERE job_id = NEW.job_id) != 'Open'
                BEGIN
                    SELECT RAISE(ABORT, 'Applications may only be added to open jobs.');
                END;
                """
            )
            resume_columns = {
                row["name"]
                for row in self._connection.execute("PRAGMA table_info(resumes)").fetchall()
            }
            if "content_hash" not in resume_columns:
                self._connection.execute("ALTER TABLE resumes ADD COLUMN content_hash TEXT")
            self._connection.execute("DROP INDEX IF EXISTS idx_resumes_candidate_hash")
            self._connection.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_resumes_candidate_hash_filename
                ON resumes(candidate_id, content_hash, filename)
                WHERE content_hash IS NOT NULL
                """
            )
            version = self._connection.execute("PRAGMA user_version").fetchone()[0]
            if version < 2:
                self._connection.execute("PRAGMA user_version = 2")

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def create_job(self, job: dict[str, Any]) -> str:
        title = str(job.get("title", "")).strip()
        description = str(job.get("description", "")).strip()
        if not title or not description:
            raise ValueError("A job title and description are required.")
        status = job.get("status", "Open")
        if status not in JOB_STATUSES:
            raise ValueError(f"Job status must be one of: {', '.join(JOB_STATUSES)}.")
        job_id = job.get("job_id") or f"JOB-{uuid.uuid4().hex[:10].upper()}"
        with self._lock, self._connection:
            self._connection.execute(
                """
                INSERT INTO jobs (
                    job_id, title, department, description, required_skills,
                    preferred_skills, minimum_experience, required_education,
                    employment_type, location, status, is_demo, posted_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    title,
                    str(job.get("department", "")).strip(),
                    description,
                    _as_json(job.get("required_skills", [])),
                    _as_json(job.get("preferred_skills", [])),
                    job.get("minimum_experience_years"),
                    str(job.get("required_education", "")).strip(),
                    str(job.get("employment_type", "Full-time")),
                    str(job.get("location", "Remote")).strip(),
                    status,
                    int(bool(job.get("is_demo", False))),
                    job.get("posted_at") or _now(),
                ),
            )
        if not bool(job.get("is_demo", False)):
            self.record_activity("Job created", job_id, title)
        return job_id

    def update_job(self, job_id: str, changes: dict[str, Any]) -> None:
        allowed = {
            "title",
            "department",
            "description",
            "required_skills",
            "preferred_skills",
            "minimum_experience_years",
            "required_education",
            "employment_type",
            "location",
            "status",
        }
        updates = {key: value for key, value in changes.items() if key in allowed}
        if not updates:
            return
        if "status" in updates and updates["status"] not in JOB_STATUSES:
            raise ValueError(f"Job status must be one of: {', '.join(JOB_STATUSES)}.")
        if "title" in updates and not str(updates["title"]).strip():
            raise ValueError("A job title cannot be empty.")
        if "description" in updates and not str(updates["description"]).strip():
            raise ValueError("A job description cannot be empty.")
        assignments = []
        values = []
        for key, value in updates.items():
            column = {
                "required_skills": "required_skills",
                "preferred_skills": "preferred_skills",
                "minimum_experience_years": "minimum_experience",
            }.get(key, key)
            assignments.append(f"{column} = ?")
            values.append(_as_json(value) if key in ("required_skills", "preferred_skills") else value)
        values.append(job_id)
        with self._lock, self._connection:
            current = self._connection.execute(
                "SELECT title, status FROM jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
            if current is None:
                raise KeyError(f"Job {job_id} does not exist.")
            cursor = self._connection.execute(
                f"UPDATE jobs SET {', '.join(assignments)} WHERE job_id = ?",
                values,
            )
            if cursor.rowcount == 0:
                raise KeyError(f"Job {job_id} does not exist.")
            if "status" in updates and updates["status"] != current["status"]:
                event = "Job closed" if updates["status"] == "Closed" else "Job reopened"
            else:
                event = "Job updated"
            updated_title = str(updates.get("title", current["title"]))
        self.record_activity(event, job_id, updated_title)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
        return self._job_dict(row) if row else None

    def list_jobs(
        self,
        *,
        status: str | None = None,
        department: str | None = None,
        search: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if status and status != "All":
            clauses.append("j.status = ?")
            params.append(status)
        if department and department != "All":
            clauses.append("j.department = ?")
            params.append(department)
        if search:
            clauses.append("(j.title LIKE ? OR j.description LIKE ? OR j.job_id LIKE ?)")
            params.extend([f"%{search}%"] * 3)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"""
            SELECT j.*,
                COUNT(DISTINCT a.application_id) AS application_count,
                SUM(CASE WHEN a.shortlisted = 1 THEN 1 ELSE 0 END) AS shortlist_count,
                SUM(CASE WHEN a.status IN ('Received', 'Under Review') THEN 1 ELSE 0 END) AS pending_count
            FROM jobs j
            LEFT JOIN applications a ON a.job_id = j.job_id
            {where}
            GROUP BY j.job_id
            ORDER BY j.posted_at DESC, j.title COLLATE NOCASE
        """
        with self._lock:
            rows = self._connection.execute(query, params).fetchall()
        output = []
        for row in rows:
            item = self._job_dict(row)
            item["application_count"] = row["application_count"] or 0
            item["shortlist_count"] = row["shortlist_count"] or 0
            item["pending_count"] = row["pending_count"] or 0
            output.append(item)
        return output

    @staticmethod
    def _job_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            **dict(row),
            "required_skills": json.loads(row["required_skills"]),
            "preferred_skills": json.loads(row["preferred_skills"]),
            "minimum_experience_years": row["minimum_experience"],
            "is_demo": bool(row["is_demo"]),
        }

    @staticmethod
    def _identity_key(candidate: dict[str, Any]) -> str | None:
        email = (candidate.get("email") or "").strip().casefold()
        if email:
            return f"email:{email}"
        phone = re.sub(r"\D", "", candidate.get("phone") or "")
        if phone:
            return f"phone:{phone}"
        return None

    def record_activity(
        self,
        event: str,
        job_id: str | None = None,
        job_title: str = "",
        application_count: int = 0,
        top_score: float | None = None,
    ) -> None:
        if not event.strip():
            raise ValueError("An activity event description is required.")
        if application_count < 0:
            raise ValueError("Application count cannot be negative.")
        with self._lock, self._connection:
            self._connection.execute(
                """
                INSERT INTO activity_history (
                    created_at, event, job_id, job_title, application_count, top_score
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    _now(),
                    event.strip(),
                    job_id,
                    job_title.strip(),
                    application_count,
                    top_score,
                ),
            )

    def list_activity(self, limit: int = 100) -> list[dict[str, Any]]:
        if limit <= 0:
            raise ValueError("Activity history limit must be positive.")
        with self._lock:
            rows = self._connection.execute(
                """
                SELECT activity_id, created_at, event, job_id, job_title,
                    application_count, top_score
                FROM activity_history
                ORDER BY activity_id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def save_application(
        self,
        *,
        candidate: dict[str, Any],
        job_id: str,
        resume: dict[str, Any],
        result: dict[str, Any],
        applied_at: str | None = None,
    ) -> dict[str, Any]:
        """Store extracted profile metadata and score, never the original resume bytes/text."""
        candidate_id = f"CAND-{uuid.uuid4().hex[:12].upper()}"
        resume_id = f"RES-{uuid.uuid4().hex[:12].upper()}"
        application_id = f"APP-{uuid.uuid4().hex[:12].upper()}"
        now = _now()
        candidate_name = str(candidate.get("name") or "Not Found")
        email = candidate.get("email") or None
        phone = candidate.get("phone") or None
        content_hash = str(resume.get("content_hash") or "").strip() or None
        identity = self._identity_key(candidate)
        if identity is None and content_hash:
            identity = f"resume-sha256:{content_hash}"
        job_title = ""
        with self._lock, self._connection:
            job = self._connection.execute(
                "SELECT title, status FROM jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
            if job is None:
                raise KeyError(f"Job {job_id} does not exist.")
            if job["status"] != "Open":
                raise ValueError("This job is closed and cannot receive new applications.")
            job_title = job["title"]
            if identity:
                existing = self._connection.execute(
                    "SELECT candidate_id FROM candidates WHERE identity_key = ?",
                    (identity,),
                ).fetchone()
                if existing:
                    candidate_id = existing["candidate_id"]
                    self._connection.execute(
                        "UPDATE candidates SET name = ?, email = ?, phone = ? WHERE candidate_id = ?",
                        (candidate_name, email, phone, candidate_id),
                    )
                else:
                    self._connection.execute(
                        """
                        INSERT INTO candidates (candidate_id, identity_key, name, email, phone, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (candidate_id, identity, candidate_name, email, phone, now),
                    )
            else:
                self._connection.execute(
                    """
                    INSERT INTO candidates (candidate_id, identity_key, name, email, phone, created_at)
                    VALUES (?, NULL, ?, ?, ?, ?)
                    """,
                    (candidate_id, candidate_name, email, phone, now),
                )

            screening_result = dict(result)
            screening_result["candidate_id"] = candidate_id
            existing_resume = None
            if content_hash:
                existing_resume = self._connection.execute(
                    """
                    SELECT resume_id FROM resumes
                    WHERE candidate_id = ? AND content_hash = ? AND filename = ?
                    """,
                    (candidate_id, content_hash, str(resume.get("filename") or "Not Found")),
                ).fetchone()
            if existing_resume:
                resume_id = existing_resume["resume_id"]
            else:
                self._connection.execute(
                    """
                    INSERT INTO resumes (
                        resume_id, candidate_id, filename, content_hash, skills, sections,
                        experience_years, quality_checks, uploaded_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        resume_id,
                        candidate_id,
                        str(resume.get("filename") or "Not Found"),
                        content_hash,
                        _as_json(resume.get("skills", [])),
                        _as_json(resume.get("sections", {})),
                        resume.get("experience_years"),
                        _as_json(resume.get("quality_checks", {})),
                        now,
                    ),
                )
            existing_application = self._connection.execute(
                "SELECT application_id FROM applications WHERE candidate_id = ? AND job_id = ?",
                (candidate_id, job_id),
            ).fetchone()
            if existing_application:
                application_id = existing_application["application_id"]
                self._connection.execute(
                    """
                    UPDATE applications
                    SET resume_id = ?, score = ?, screening_result = ?, updated_at = ?
                    WHERE application_id = ?
                    """,
                    (
                        resume_id,
                        screening_result["overall_score"],
                        _as_json(screening_result),
                        now,
                        application_id,
                    ),
                )
                created = False
            else:
                self._connection.execute(
                    """
                    INSERT INTO applications (
                        application_id, candidate_id, job_id, resume_id,
                        score, screening_result, status, shortlisted, applied_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 'Received', 0, ?, ?)
                    """,
                    (
                        application_id,
                        candidate_id,
                        job_id,
                        resume_id,
                        screening_result["overall_score"],
                        _as_json(screening_result),
                        applied_at or now,
                        now,
                    ),
                )
                created = True
        self.record_activity(
            "Application added" if created else "Application re-screened",
            job_id,
            job_title,
            application_count=1,
            top_score=float(screening_result["overall_score"]),
        )
        return {
            "application_id": application_id,
            "candidate_id": candidate_id,
            "resume_id": resume_id,
            "created": created,
        }

    def list_applications(
        self,
        *,
        job_id: str | None = None,
        status: str | None = None,
        shortlisted: bool | None = None,
        search: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if job_id and job_id != "All":
            clauses.append("a.job_id = ?")
            params.append(job_id)
        if status and status != "All":
            clauses.append("a.status = ?")
            params.append(status)
        if shortlisted is not None:
            clauses.append("a.shortlisted = ?")
            params.append(int(shortlisted))
        if search:
            clauses.append(
                "(c.name LIKE ? OR c.email LIKE ? OR r.filename LIKE ? OR j.title LIKE ?)"
            )
            params.extend([f"%{search}%"] * 4)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = self._connection.execute(
                f"""
                SELECT a.*, c.name, c.email, c.phone, j.title AS job_title,
                    j.department, j.status AS job_status, j.is_demo,
                    r.filename, r.skills, r.sections, r.experience_years, r.quality_checks
                FROM applications a
                JOIN candidates c ON c.candidate_id = a.candidate_id
                JOIN jobs j ON j.job_id = a.job_id
                JOIN resumes r ON r.resume_id = a.resume_id
                {where}
                ORDER BY a.applied_at DESC, a.application_id
                """,
                params,
            ).fetchall()
        results = []
        for row in rows:
            item = dict(row)
            item["screening_result"] = json.loads(item["screening_result"])
            item["skills"] = json.loads(item["skills"])
            item["sections"] = json.loads(item["sections"])
            item["quality_checks"] = json.loads(item["quality_checks"])
            item["shortlisted"] = bool(item["shortlisted"])
            item["is_demo"] = bool(item["is_demo"])
            results.append(item)
        return results

    def update_application_status(self, application_id: str, status: str) -> None:
        if status not in APPLICATION_STATUSES:
            raise ValueError(f"Application status must be one of: {', '.join(APPLICATION_STATUSES)}.")
        shortlisted = int(status in ("Shortlisted", "Selected"))
        with self._lock, self._connection:
            application = self._connection.execute(
                """
                SELECT a.job_id, j.title FROM applications a
                JOIN jobs j ON j.job_id = a.job_id
                WHERE a.application_id = ?
                """,
                (application_id,),
            ).fetchone()
            if application is None:
                raise KeyError(f"Application {application_id} does not exist.")
            cursor = self._connection.execute(
                """
                UPDATE applications
                SET status = ?, shortlisted = ?, updated_at = ?
                WHERE application_id = ?
                """,
                (status, shortlisted, _now(), application_id),
            )
            if cursor.rowcount == 0:
                raise KeyError(f"Application {application_id} does not exist.")
        self.record_activity(
            f"Application status changed to {status}",
            application["job_id"],
            application["title"],
        )

    def set_shortlisted(self, application_id: str, shortlisted: bool) -> None:
        with self._lock, self._connection:
            row = self._connection.execute(
                """
                SELECT a.status, a.job_id, j.title FROM applications a
                JOIN jobs j ON j.job_id = a.job_id
                WHERE a.application_id = ?
                """,
                (application_id,),
            ).fetchone()
            if not row:
                raise KeyError(f"Application {application_id} does not exist.")
            status = row["status"]
            if shortlisted and status in ("Received", "Under Review"):
                status = "Shortlisted"
            elif not shortlisted and status == "Shortlisted":
                status = "Under Review"
            self._connection.execute(
                """
                UPDATE applications
                SET shortlisted = ?, status = ?, updated_at = ?
                WHERE application_id = ?
                """,
                (int(shortlisted), status, _now(), application_id),
            )
        self.record_activity(
            "Candidate shortlisted" if shortlisted else "Candidate removed from shortlist",
            row["job_id"],
            row["title"],
        )

    def summary(self) -> dict[str, int]:
        with self._lock:
            jobs = self._connection.execute(
                "SELECT COUNT(*) total, SUM(status = 'Open') open, SUM(status = 'Closed') closed FROM jobs"
            ).fetchone()
            candidates = self._connection.execute(
                "SELECT COUNT(*) FROM candidates"
            ).fetchone()[0]
            resumes = self._connection.execute(
                """
                SELECT COUNT(DISTINCT COALESCE(content_hash, resume_id))
                FROM resumes
                """
            ).fetchone()[0]
            applications = self._connection.execute(
                """
                SELECT COUNT(*) total,
                    SUM(status IN ('Received', 'Under Review')) pending
                FROM applications
                """
            ).fetchone()
            shortlisted_candidates = self._connection.execute(
                "SELECT COUNT(DISTINCT candidate_id) FROM applications WHERE shortlisted = 1"
            ).fetchone()[0]
        return {
            "total_resumes": resumes or 0,
            "total_candidates": candidates or 0,
            "total_jobs": jobs["total"] or 0,
            "open_jobs": jobs["open"] or 0,
            "closed_jobs": jobs["closed"] or 0,
            "total_applications": applications["total"] or 0,
            "shortlisted_candidates": shortlisted_candidates or 0,
            "pending_applications": applications["pending"] or 0,
        }

    def clear_screening_data(self) -> None:
        """Remove candidate, resume metadata, and application rows; preserve job postings."""
        with self._lock, self._connection:
            count = self._connection.execute(
                "SELECT COUNT(*) FROM applications"
            ).fetchone()[0]
            self._connection.execute("DELETE FROM applications")
            self._connection.execute("DELETE FROM resumes")
            self._connection.execute("DELETE FROM candidates")
        self.record_activity(
            "Uploaded candidate data cleared",
            application_count=count or 0,
        )
