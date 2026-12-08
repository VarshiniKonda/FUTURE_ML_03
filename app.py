from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from src.resume_screening.assessment import (
    assess_resume_quality,
    education_alignment,
    fit_category,
    improvement_suggestions,
)
from src.resume_screening.evaluation import evaluate_rankings
from src.resume_screening.filtering import filter_applications
from src.resume_screening.job_description import JobProfile, parse_job_description
from src.resume_screening.matching import match_candidate
from src.resume_screening.parsing import ResumeParseError, ResumeProfile, parse_resume
from src.resume_screening.ranking import rank_candidates, rankings_to_csv
from src.resume_screening.recruitment_store import (
    APPLICATION_STATUSES,
    JOB_STATUSES,
    RecruitmentStore,
)
from src.resume_screening.reporting import candidate_report_pdf, screening_report_pdf
from src.resume_screening.skills import SKILL_TAXONOMY, canonicalize_skills
from src.resume_screening.visualizations import (
    application_status_chart,
    applications_by_job_chart,
    applications_timeline_chart,
    job_status_chart,
    score_distribution,
    skill_gap_chart,
)


ROOT = Path(__file__).resolve().parent
DEMO_DIR = ROOT / "data" / "demo"
DB_PATH = os.environ.get(
    "TALENTIQ_DB_PATH", str(ROOT / "data" / "runtime" / "talentiq.sqlite3")
)
MAX_RESUME_BYTES = 10 * 1024 * 1024
ALL_SKILLS = sorted(
    {
        skill
        for category in SKILL_TAXONOMY.values()
        for skill in category
    },
    key=str.casefold,
)


st.set_page_config(
    page_title="TalentIQ | Recruitment Workspace",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _inject_styles() -> None:
    st.markdown(
        """
        <style>
        :root {
            --midnight: #171329;
            --purple-dark: #29213F;
            --violet: #7041C6;
            --electric: #8B5CF6;
            --lavender: #F5F1FF;
            --lavender-soft: #EDE5FF;
            --pink: #E879B9;
            --ink: #30204F;
            --muted: #6B6480;
            --line: #E8E1F2;
        }
        .stApp { background: var(--lavender); color: var(--ink); }
        [data-testid="stHeader"] { background: rgba(245,241,255,.92); }
        [data-testid="stSidebar"] {
            background: linear-gradient(165deg, var(--midnight), var(--purple-dark));
            border-right: 1px solid rgba(255,255,255,.08);
        }
        [data-testid="stSidebar"] * { color: #F6F2FF; }
        [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { color: #D7CDEA; }
        [data-testid="stSidebar"] [data-testid="stCheckbox"] label { color: #FFFFFF; }
        .brand-mark {
            display:flex; align-items:center; gap:11px; margin:4px 0 3px;
            font-size:1.55rem; font-weight:800; letter-spacing:-.04em; color:#FFFFFF;
        }
        .brand-icon {
            display:grid; place-items:center; width:38px; height:38px;
            border-radius:13px; color:#fff; font-size:20px;
            background:linear-gradient(145deg,#8B5CF6,#E879B9);
            box-shadow:0 6px 18px rgba(139,92,246,.35);
        }
        .brand-subtitle { color:#CFC5E2; font-size:.78rem; margin:0 0 23px 49px; }
        .topline {
            display:inline-flex; gap:8px; align-items:center; border:1px solid #E5D9F6;
            background:rgba(255,255,255,.78); border-radius:999px; padding:6px 11px;
            color:#7041C6; font-size:.78rem; font-weight:650;
        }
        .hero-title { color:#24183E; font-size:2.05rem; font-weight:800; letter-spacing:-.045em; margin:.25rem 0 0; }
        .hero-copy { color:#6B6480; margin:.3rem 0 1.1rem; }
        .section-title { color:#30204F; font-size:1.28rem; font-weight:750; letter-spacing:-.02em; }
        .section-copy { color:#6B6480; margin-top:-.55rem; margin-bottom:1rem; }
        .privacy-note {
            border:1px solid #DCCFF0; background:#FBF9FF; padding:10px 14px;
            border-radius:12px; color:#55476D; font-size:.88rem; margin:10px 0 18px;
        }
        .stMetric {
            background:#FFFFFF; border:1px solid #E8E1F2; border-radius:16px;
            padding:16px 18px; box-shadow:0 5px 16px rgba(48,32,79,.045);
        }
        [data-testid="stMetricLabel"] { color:#6B6480; }
        [data-testid="stMetricValue"] { color:#30204F; font-weight:750; }
        [data-testid="stMetricDelta"] { color:#7041C6; }
        div[data-testid="stVerticalBlockBorderWrapper"] {
            border-color:#E8E1F2; border-radius:16px; background:#FFFFFF;
            box-shadow:0 5px 18px rgba(48,32,79,.04);
        }
        .stButton > button, .stDownloadButton > button {
            border-radius:10px; border:1px solid #7041C6; background:#7041C6;
            color:#FFFFFF; font-weight:650; transition:all .15s ease;
        }
        .stButton > button:hover, .stDownloadButton > button:hover {
            background:#5C32AA; border-color:#5C32AA; color:#FFFFFF;
            box-shadow:0 5px 13px rgba(112,65,198,.2);
        }
        .stTextInput input, .stTextArea textarea, .stNumberInput input,
        [data-baseweb="select"] > div {
            border-radius:10px !important; border-color:#DED5EC !important;
            background:#FFFFFF !important; color:#30204F !important;
        }
        [data-testid="stFileUploader"] section {
            background:#FBF9FF; border:1.5px dashed #BBA6E4;
            border-radius:14px; padding:12px;
        }
        [data-testid="stFileUploader"] button { border-radius:9px; }
        [data-testid="stDataFrame"] { border:1px solid #E8E1F2; border-radius:12px; overflow:hidden; }
        [data-testid="stExpander"] {
            border:1px solid #E8E1F2; border-radius:12px; background:#FFFFFF;
        }
        [data-testid="stTabs"] button { color:#6B6480; }
        [data-testid="stTabs"] button[aria-selected="true"] {
            color:#7041C6; border-bottom-color:#7041C6;
        }
        .skill-chip {
            display:inline-block; padding:4px 9px; margin:3px 4px 3px 0;
            border-radius:999px; font-size:.78rem; font-weight:650;
            background:#EDE5FF; color:#56319A; border:1px solid #E1D5F5;
        }
        .skill-chip.good { background:#EAF7EF; color:#17733A; border-color:#CDEBD7; }
        .skill-chip.gap { background:#FFF5E7; color:#9A5700; border-color:#F4D6A9; }
        .skill-chip.pink { background:#FFF0F8; color:#9A3D78; border-color:#F4D2E7; }
        .mode-pill {
            display:inline-block; padding:5px 10px; border-radius:999px;
            background:#F0E9FF; color:#633CB0; font-size:.78rem; font-weight:700;
        }
        .small-note { color:#6B6480; font-size:.82rem; }
        .stProgress > div > div > div > div { background:#8B5CF6; }
        @media (max-width: 760px) {
            .hero-title { font-size:1.6rem; }
            .brand-subtitle { margin-bottom:12px; }
            section.main > div { padding-left:.75rem; padding-right:.75rem; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


@st.cache_resource
def _store(path: str) -> RecruitmentStore:
    store = RecruitmentStore(path)
    _seed_demo_jobs(store)
    return store


def _seed_demo_jobs(store: RecruitmentStore) -> None:
    with (DEMO_DIR / "jobs.json").open(encoding="utf-8") as file:
        jobs = json.load(file)
    for item in jobs:
        if store.get_job(item["job_id"]) is None:
            store.create_job(
                {
                    "job_id": item["job_id"],
                    "title": item["title"],
                    "department": "Data & Technology",
                    "description": item["description"],
                    "required_skills": item["required_skills"],
                    "preferred_skills": item["preferred_skills"],
                    "minimum_experience_years": item["minimum_experience_years"],
                    "required_education": "",
                    "employment_type": "Full-time",
                    "location": "Flexible",
                    "is_demo": True,
                }
            )


def _job_profile(job: dict[str, Any]) -> JobProfile:
    return parse_job_description(
        job.get("description", ""),
        job.get("required_skills", []),
        job.get("preferred_skills", []),
        job.get("minimum_experience_years"),
    )


def _job_fingerprint(job: dict[str, Any]) -> str:
    payload = {
        "description": job.get("description", ""),
        "required_skills": job.get("required_skills", []),
        "preferred_skills": job.get("preferred_skills", []),
        "minimum_experience_years": job.get("minimum_experience_years"),
        "required_education": job.get("required_education", ""),
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


@st.cache_data(show_spinner=False)
def _synthetic_applications(job_data: tuple[dict[str, Any], ...]) -> list[dict[str, Any]]:
    with (DEMO_DIR / "candidates.json").open(encoding="utf-8") as file:
        candidates = json.load(file)
    applications: list[dict[str, Any]] = []
    statuses = ("Received", "Under Review", "Shortlisted", "Rejected")
    for job in job_data:
        profile_job = _job_profile(job)
        for index, candidate in enumerate(candidates):
            profile = parse_resume(
                f"{candidate['candidate_id']}.txt", candidate["text"].encode("utf-8")
            )
            result = match_candidate(
                candidate["candidate_id"],
                profile.text,
                profile.skills,
                profile_job,
                profile.experience_years,
                excluded_terms=[profile.name],
            )
            quality = assess_resume_quality(profile)
            result.update(
                {
                    "candidate_id": candidate["candidate_id"],
                    "name": profile.name or "Not detected",
                    "email": "Not detected",
                    "phone": "Not detected",
                    "filename": "Synthetic text profile",
                    "skills": profile.skills,
                    "sections": profile.sections,
                    "experience_years": profile.experience_years,
                    "quality_checks": quality,
                    "job_id": job["job_id"],
                    "job_title": job["title"],
                    "department": job.get("department", ""),
                    "application_id": f"DEMO-{job['job_id']}-{candidate['candidate_id']}",
                    "status": statuses[(index + len(job["job_id"])) % len(statuses)],
                    "shortlisted": statuses[(index + len(job["job_id"])) % len(statuses)]
                    == "Shortlisted",
                    "applied_at": f"2025-01-{(index % 27) + 1:02d}T12:00:00+00:00",
                    "is_demo": True,
                    "fit_category": fit_category(result["overall_score"]),
                    "education_alignment": education_alignment(
                        profile.sections.get("education"),
                        job.get("required_education", ""),
                    ),
                    "improvement_suggestions": improvement_suggestions(
                        result["missing_required_skills"], quality
                    ),
                    "job_fingerprint": _job_fingerprint(job),
                    "needs_rescreening": False,
                }
            )
            applications.append(result)
    return applications


@st.cache_data(show_spinner=False)
def _synthetic_benchmark_summary() -> list[dict[str, Any]]:
    with (DEMO_DIR / "jobs.json").open(encoding="utf-8") as file:
        benchmark_jobs = json.load(file)
    with (DEMO_DIR / "candidates.json").open(encoding="utf-8") as file:
        candidates = json.load(file)
    summary = []
    for benchmark in benchmark_jobs:
        job = parse_job_description(
            benchmark["description"],
            benchmark["required_skills"],
            benchmark["preferred_skills"],
            benchmark.get("minimum_experience_years"),
        )
        results = []
        for candidate in candidates:
            profile = parse_resume(
                f"{candidate['candidate_id']}.txt", candidate["text"].encode("utf-8")
            )
            results.append(
                match_candidate(
                    candidate["candidate_id"],
                    profile.text,
                    profile.skills,
                    job,
                    profile.experience_years,
                    excluded_terms=[profile.name],
                )
            )
        evaluated = evaluate_rankings(
            [item["candidate_id"] for item in rank_candidates(results)],
            benchmark["relevance"],
            k=5,
        )
        summary.append(
            {
                "Synthetic role": benchmark["title"],
                "Precision@5": evaluated["precision_at_k"],
                "NDCG@5": evaluated["ndcg_at_k"],
                "Labeled candidates": evaluated["benchmark_candidates"],
            }
        )
    return summary


def _app_state_defaults() -> None:
    defaults = {
        "demo_mode": False,
        "uploaded_results": [],
        "upload_errors": [],
        "demo_status_overrides": {},
        "custom_job_id": None,
        "last_analysis_key": None,
        "last_analysis_application_ids": [],
        "last_screening_notice": None,
        "clear_notice": None,
        "flash_notice": None,
        "_prefer_application_job_id": None,
        "upload_batch_signature": None,
        "upload_selection": [],
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _chips(values: list[str], kind: str = "") -> None:
    if not values:
        st.caption("None detected")
        return
    html = "".join(
        f'<span class="skill-chip {kind}">{_escape(value)}</span>' for value in values
    )
    st.markdown(html, unsafe_allow_html=True)


def _escape(value: Any) -> str:
    text = str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def _empty_if_none(value: Any) -> str:
    return str(value).strip() if value is not None and str(value).strip() else "Not detected"


def _flash(message: str) -> None:
    st.session_state["flash_notice"] = message


def _real_applications(store: RecruitmentStore, jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    job_by_id = {job["job_id"]: job for job in jobs}
    rows = []
    for item in store.list_applications():
        result = item.pop("screening_result")
        job = job_by_id.get(item["job_id"])
        current_fingerprint = _job_fingerprint(job) if job else ""
        stale = result.get("job_fingerprint") != current_fingerprint
        row = {**result, **item}
        row["overall_score"] = None if stale else result.get("overall_score")
        row["fit_category"] = "Needs re-screening" if stale else fit_category(
            float(result.get("overall_score", 0))
        )
        row["needs_rescreening"] = stale
        row["is_demo"] = False
        row["name"] = item.get("name") or "Not detected"
        row["email"] = item.get("email") or "Not detected"
        row["phone"] = item.get("phone") or "Not detected"
        row["quality_checks"] = item.get("quality_checks") or result.get("quality_checks", {})
        row["education_alignment"] = result.get("education_alignment", "Not assessed")
        row["improvement_suggestions"] = result.get("improvement_suggestions", [])
        rows.append(row)
    return rows


def _display_applications(
    demo_mode: bool,
    store: RecruitmentStore,
    jobs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if demo_mode:
        demo_jobs = tuple(
            {key: job.get(key) for key in (
                "job_id", "title", "department", "description", "required_skills",
                "preferred_skills", "minimum_experience_years", "required_education",
            )}
            for job in jobs
        )
        rows = _synthetic_applications(demo_jobs)
        overrides = st.session_state["demo_status_overrides"]
        for row in rows:
            if row["application_id"] in overrides:
                row["status"] = overrides[row["application_id"]]
                row["shortlisted"] = row["status"] in ("Shortlisted", "Selected")
        return rows
    return _real_applications(store, jobs)


def _current_job_settings(
    store: RecruitmentStore, open_jobs: list[dict[str, Any]]
) -> tuple[dict[str, Any], JobProfile, bool] | None:
    modes = ["Use an open job", "Create a custom job"]
    if not open_jobs:
        modes = ["Create a custom job"]
    mode = st.radio(
        "Screening role",
        modes,
        horizontal=True,
        key="job_selection_mode",
        label_visibility="collapsed",
    )
    if mode == "Use an open job":
        job_by_label = {
            f"{job['title']}  ·  {job['department'] or 'General'}": job
            for job in open_jobs
        }
        labels = list(job_by_label)
        if not labels:
            st.info("There are no open jobs yet. Create a role below to start screening.")
            return None
        selected_label = st.selectbox("Open role", labels, key="selected_job_label")
        job = job_by_label[selected_label]
        selected_id = job["job_id"]
        if st.session_state.get("_loaded_job_id") != selected_id:
            st.session_state["job_description_input"] = job["description"]
            st.session_state["required_skill_input"] = job["required_skills"]
            st.session_state["preferred_skill_input"] = job["preferred_skills"]
            st.session_state["minimum_experience_input"] = (
                float(job["minimum_experience_years"])
                if job["minimum_experience_years"] is not None
                else 0.0
            )
            st.session_state["education_input"] = job["required_education"]
            st.session_state["_loaded_job_id"] = selected_id
            st.session_state["_loaded_job_mode"] = mode
        return job, _job_profile(job), False

    custom_id = st.session_state.get("custom_job_id")
    custom_job = store.get_job(custom_id) if custom_id else None
    if st.session_state.get("_loaded_job_mode") != mode:
        st.session_state["job_description_input"] = (
            custom_job["description"] if custom_job else ""
        )
        initial = parse_job_description(st.session_state["job_description_input"])
        st.session_state["required_skill_input"] = initial.required_skills
        st.session_state["preferred_skill_input"] = initial.preferred_skills
        st.session_state["minimum_experience_input"] = (
            float(initial.minimum_experience_years or 0)
        )
        st.session_state["education_input"] = (
            custom_job.get("required_education", "") if custom_job else ""
        )
        st.session_state["_loaded_job_mode"] = mode
        st.session_state["_loaded_job_id"] = custom_id
    title = st.text_input(
        "Role title", value=custom_job["title"] if custom_job else "",
        key="custom_job_title", placeholder="e.g. Associate Data Scientist",
    )
    return {
        "job_id": custom_id,
        "title": title.strip() or "Custom screening role",
        "department": custom_job.get("department", "General") if custom_job else "General",
        "description": st.session_state.get("job_description_input", ""),
        "required_skills": [],
        "preferred_skills": [],
        "minimum_experience_years": None,
        "required_education": "",
        "status": "Open",
        "is_demo": False,
    }, parse_job_description(st.session_state.get("job_description_input", "")), True


def _job_management(store: RecruitmentStore, jobs: list[dict[str, Any]], applications: list[dict[str, Any]]) -> None:
    st.markdown('<div id="jobs"></div>', unsafe_allow_html=True)
    st.markdown("## Job management")
    st.caption("Create and manage open roles. Only open jobs can receive new screening runs.")

    department_options = ["All"] + sorted(
        {job["department"] for job in jobs if job.get("department")}
    )
    col_search, col_status, col_department = st.columns([2, 1, 1])
    with col_search:
        search = st.text_input("Search jobs", key="job_search")
    with col_status:
        status_filter = st.selectbox("Job status", ["All", *JOB_STATUSES], key="job_status_filter")
    with col_department:
        department_filter = st.selectbox("Department", department_options, key="job_department_filter")
    visible_jobs = store.list_jobs(
        search=search, status=status_filter, department=department_filter
    )
    if visible_jobs:
        counts_by_job: dict[str, dict[str, int]] = {}
        for application in applications:
            bucket = counts_by_job.setdefault(
                application["job_id"], {"applications": 0, "shortlisted": 0}
            )
            bucket["applications"] += 1
            bucket["shortlisted"] += int(bool(application.get("shortlisted")))
        for job in visible_jobs:
            counts = counts_by_job.get(job["job_id"], {})
            job["application_count"] = counts.get("applications", 0)
            job["shortlist_count"] = counts.get("shortlisted", 0)
        table = pd.DataFrame(
            [
                {
                    "Role": job["title"],
                    "Department": job["department"] or "—",
                    "Status": job["status"],
                    "Applications": job["application_count"],
                    "Shortlisted": job["shortlist_count"],
                    "Type": job["employment_type"],
                    "Location": job["location"],
                }
                for job in visible_jobs
            ]
        )
        st.dataframe(table, width="stretch", hide_index=True)
        for job in visible_jobs:
            with st.expander(f"{job['title']}  ·  {job['status']}  ·  {job['job_id']}"):
                form_key = f"edit_job_{job['job_id']}"
                with st.form(form_key):
                    c1, c2 = st.columns(2)
                    title = c1.text_input("Role title", value=job["title"])
                    department = c2.text_input("Department", value=job["department"])
                    description = st.text_area(
                        "Description", value=job["description"], height=130,
                        key=f"description_{job['job_id']}",
                    )
                    skills1, skills2 = st.columns(2)
                    required = skills1.text_input(
                        "Required skills (comma separated)",
                        value=", ".join(job["required_skills"]),
                    )
                    preferred = skills2.text_input(
                        "Preferred skills (comma separated)",
                        value=", ".join(job["preferred_skills"]),
                    )
                    meta1, meta2, meta3 = st.columns(3)
                    minimum = meta1.number_input(
                        "Minimum experience (years)",
                        min_value=0.0, value=float(job["minimum_experience_years"] or 0),
                        step=0.5,
                    )
                    education = meta2.text_input(
                        "Education requirement", value=job["required_education"]
                    )
                    location = meta3.text_input("Location", value=job["location"])
                    submitted = st.form_submit_button("Save job changes")
                if submitted:
                    store.update_job(
                        job["job_id"],
                        {
                            "title": title.strip(),
                            "department": department.strip(),
                            "description": description,
                            "required_skills": _split_skills(required),
                            "preferred_skills": _split_skills(preferred),
                            "minimum_experience_years": minimum or None,
                            "required_education": education.strip(),
                            "location": location.strip(),
                        },
                    )
                    st.session_state["uploaded_results"] = _real_applications(
                        store, store.list_jobs()
                    )
                    if st.session_state.get("_loaded_job_id") == job["job_id"]:
                        st.session_state["job_description_input"] = description
                        st.session_state["required_skill_input"] = _split_skills(required)
                        st.session_state["preferred_skill_input"] = _split_skills(preferred)
                        st.session_state["minimum_experience_input"] = minimum
                        st.session_state["education_input"] = education.strip()
                        st.session_state["_inferred_description"] = description
                        st.session_state["selected_job_label"] = (
                            f"{title.strip()}  ·  {department.strip() or 'General'}"
                        )
                    _flash("Job details saved. Existing screening results may need re-screening.")
                    st.rerun()
                open_close_label = "Close job" if job["status"] == "Open" else "Reopen job"
                if st.button(open_close_label, key=f"toggle_job_{job['job_id']}"):
                    new_status = "Closed" if job["status"] == "Open" else "Open"
                    store.update_job(job["job_id"], {"status": new_status})
                    _flash(f"{job['title']} is now {new_status.lower()}.")
                    st.rerun()
    else:
        st.info("No roles match these filters.")

    with st.expander("＋  Create a new job posting", expanded=False):
        with st.form("create_job_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            new_title = c1.text_input("Job title", placeholder="Product Data Analyst")
            new_department = c2.text_input("Department", placeholder="Analytics")
            new_description = st.text_area("Job description", height=120)
            c3, c4 = st.columns(2)
            new_required = c3.text_input("Required skills", placeholder="Python, SQL, Pandas")
            new_preferred = c4.text_input("Preferred skills", placeholder="Git, Power BI")
            c5, c6, c7 = st.columns(3)
            new_experience = c5.number_input("Minimum experience", min_value=0.0, step=0.5)
            new_education = c6.text_input("Education requirement")
            new_location = c7.text_input("Location", value="Flexible")
            create_job = st.form_submit_button("Create open job")
        if create_job:
            try:
                job_id = store.create_job(
                    {
                        "title": new_title,
                        "department": new_department,
                        "description": new_description,
                        "required_skills": _split_skills(new_required),
                        "preferred_skills": _split_skills(new_preferred),
                        "minimum_experience_years": new_experience or None,
                        "required_education": new_education,
                        "location": new_location,
                        "status": "Open",
                    }
                )
                st.session_state["custom_job_id"] = job_id
                _flash("Job created and ready for screening.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))


def _split_skills(text: str) -> list[str]:
    return canonicalize_skills(
        [piece.strip() for piece in text.replace(";", ",").split(",") if piece.strip()]
    )


def _record_result(
    profile: ResumeProfile, job: dict[str, Any], job_profile: JobProfile
) -> tuple[dict[str, Any], dict[str, Any]]:
    quality = assess_resume_quality(profile)
    result = match_candidate(
        f"UPLOAD-{hashlib.sha256((profile.filename + (profile.email or '')).encode()).hexdigest()[:10].upper()}",
        profile.text,
        profile.skills,
        job_profile,
        profile.experience_years,
        excluded_terms=[profile.name, profile.email, profile.phone],
    )
    result.update(
        {
            "name": profile.name or "Not detected",
            "email": profile.email or "Not detected",
            "phone": profile.phone or "Not detected",
            "filename": profile.filename,
            "skills": profile.skills,
            "sections": profile.sections,
            "experience_years": profile.experience_years,
            "quality_checks": quality,
            "job_id": job["job_id"],
            "job_title": job["title"],
            "department": job.get("department", ""),
            "fit_category": fit_category(result["overall_score"]),
            "education_alignment": education_alignment(
                profile.sections.get("education"), job.get("required_education", "")
            ),
            "improvement_suggestions": improvement_suggestions(
                result["missing_required_skills"], quality
            ),
            "job_fingerprint": _job_fingerprint(job),
            "needs_rescreening": False,
            "is_demo": False,
        }
    )
    candidate = {
        "name": profile.name,
        "email": profile.email,
        "phone": profile.phone,
    }
    resume = {
        "filename": profile.filename,
        "skills": profile.skills,
        "sections": profile.sections,
        "experience_years": profile.experience_years,
        "quality_checks": quality,
    }
    return candidate, {**resume, "result": result}


def _job_editable_fields(
    source: dict[str, Any], required: list[str], preferred: list[str],
    minimum: float, education: str,
) -> dict[str, Any]:
    return {
        "description": source["description"],
        "required_skills": required,
        "preferred_skills": preferred,
        "minimum_experience_years": minimum or None,
        "required_education": education.strip(),
    }


def _update_status(
    store: RecruitmentStore, row: dict[str, Any], status: str, demo_mode: bool
) -> None:
    if demo_mode:
        st.session_state["demo_status_overrides"][row["application_id"]] = status
    else:
        store.update_application_status(row["application_id"], status)
        st.session_state["uploaded_results"] = _real_applications(
            store, store.list_jobs()
        )


def _update_shortlist(
    store: RecruitmentStore, row: dict[str, Any], value: bool, demo_mode: bool
) -> None:
    if demo_mode:
        st.session_state["demo_status_overrides"][row["application_id"]] = (
            "Shortlisted" if value else "Under Review"
        )
    else:
        store.set_shortlisted(row["application_id"], value)
        st.session_state["uploaded_results"] = _real_applications(
            store, store.list_jobs()
        )


def _clear_uploaded_candidate_data() -> None:
    store = _store(DB_PATH)
    store.clear_screening_data()
    st.session_state["uploaded_results"] = []
    st.session_state["upload_errors"] = []
    st.session_state["last_analysis_key"] = None
    st.session_state["last_analysis_application_ids"] = []
    st.session_state["upload_batch_signature"] = None
    st.session_state["upload_selection"] = []
    st.session_state["clear_notice"] = (
        "Uploaded candidate records and screening results cleared. Job postings were retained."
    )
    st.session_state.pop("resume_uploader", None)


def _render_candidate_details(
    row: dict[str, Any], store: RecruitmentStore, demo_mode: bool
) -> None:
    st.markdown(f"### {row.get('name') or 'Not detected'}")
    st.caption(f"{row.get('job_title', 'Role')}  ·  {row.get('candidate_id', '')}")
    if row.get("needs_rescreening"):
        st.warning("The job criteria have changed since this result. Re-screen the resume before using its score.")
    cols = st.columns(4)
    score = row.get("overall_score")
    cols[0].metric("Match score", f"{score:.1f}%" if score is not None else "Needs re-screening")
    cols[1].metric("Experience detected", f"{row['experience_years']:g} yrs" if row.get("experience_years") is not None else "Not detected")
    cols[2].metric("Application status", row.get("status", "Received"))
    cols[3].metric("Resume", row.get("filename", "Not detected"))
    st.markdown("**Contact details**")
    st.write(
        f"Email: {_empty_if_none(row.get('email'))}  ·  "
        f"Phone: {_empty_if_none(row.get('phone'))}"
    )
    skill_cols = st.columns(2)
    with skill_cols[0]:
        st.markdown("**Required skills matched**")
        _chips(row.get("matched_required_skills", []), "good")
        st.markdown("**Preferred skills matched**")
        _chips(row.get("matched_preferred_skills", []), "good")
    with skill_cols[1]:
        st.markdown("**Missing required skills**")
        _chips(row.get("missing_required_skills", []), "gap")
        st.markdown("**Missing preferred skills**")
        _chips(row.get("missing_preferred_skills", []), "pink")
    st.markdown("**Matching explanation**")
    st.write(row.get("matching_explanation", "Not available."))
    st.markdown("**Education alignment**")
    st.write(row.get("education_alignment", "Not assessed."))
    section_cols = st.columns(2)
    sections = row.get("sections", {})
    for col, key, title in (
        (section_cols[0], "education", "Education"),
        (section_cols[1], "experience", "Experience"),
        (section_cols[0], "projects", "Projects"),
        (section_cols[1], "certifications", "Certifications"),
        (section_cols[0], "internships", "Internships"),
    ):
        with col:
            with st.expander(title):
                st.write(sections.get(key) or "Not detected")
    quality = row.get("quality_checks", {})
    with st.expander("Resume quality and suggestions"):
        checks = quality.get("checks", [])
        if checks:
            st.dataframe(
                pd.DataFrame(
                    [{"Check": check["item"], "Detected": "Yes" if check["found"] else "No"} for check in checks]
                ),
                hide_index=True,
                width="stretch",
            )
        suggestions = row.get("improvement_suggestions", [])
        if suggestions:
            for suggestion in suggestions:
                st.write(f"• {suggestion}")
        else:
            st.write("No completeness suggestions.")

    if not row.get("needs_rescreening"):
        control1, control2, control3 = st.columns([2, 1, 1])
        current = row.get("status", "Received")
        new_status = control1.selectbox(
            "Application status",
            APPLICATION_STATUSES,
            index=APPLICATION_STATUSES.index(current) if current in APPLICATION_STATUSES else 0,
            key=f"detail_status_{row['application_id']}_{current}",
        )
        if control2.button("Save status", key=f"save_status_{row['application_id']}"):
            _update_status(store, row, new_status, demo_mode)
            _flash("Application status updated.")
            st.rerun()
        if control3.button(
            "Remove from shortlist" if row.get("shortlisted") else "Shortlist candidate",
            key=f"shortlist_{row['application_id']}",
        ):
            _update_shortlist(store, row, not row.get("shortlisted", False), demo_mode)
            _flash("Shortlist updated.")
            st.rerun()
        st.download_button(
            "Download candidate PDF report",
            data=candidate_report_pdf(row, row.get("job_title", "Role")),
            file_name=f"{row.get('candidate_id', 'candidate')}-screening-report.pdf",
            mime="application/pdf",
            key=f"report_{row['application_id']}",
        )


def _create_or_update_screening_job(
    store: RecruitmentStore,
    source_job: dict[str, Any],
    custom: bool,
    title: str,
    department: str,
    description: str,
    required: list[str],
    preferred: list[str],
    minimum: float,
    education: str,
) -> dict[str, Any]:
    if not description.strip():
        raise ValueError("Enter a job description before screening resumes.")
    if not title.strip():
        raise ValueError("Enter a role title before screening resumes.")
    changes = _job_editable_fields(
        {"description": description}, required, preferred, minimum, education
    )
    if custom:
        job_id = source_job.get("job_id")
        if job_id and store.get_job(job_id):
            existing = store.get_job(job_id)
            if existing and existing["status"] != "Open":
                raise ValueError("This job is closed. Reopen it before screening new resumes.")
            store.update_job(
                job_id,
                {
                    **changes,
                    "title": title.strip(),
                    "department": department.strip(),
                },
            )
        else:
            job_id = store.create_job(
                {
                    "title": title.strip(),
                    "department": department.strip(),
                    **changes,
                    "status": "Open",
                }
            )
            st.session_state["custom_job_id"] = job_id
        job = store.get_job(job_id)
        if job is None:
            raise RuntimeError("The screening job could not be loaded after saving.")
        return job
    if source_job["status"] != "Open":
        raise ValueError("This job is closed. Reopen it before screening new resumes.")
    store.update_job(source_job["job_id"], changes)
    job = store.get_job(source_job["job_id"])
    if job is None:
        raise RuntimeError("The selected job could not be loaded after saving.")
    return job


def main() -> None:
    _inject_styles()
    _app_state_defaults()
    store = _store(DB_PATH)

    with st.sidebar:
        st.markdown(
            '<div class="brand-mark"><span class="brand-icon">✦</span>TalentIQ</div>'
            '<div class="brand-subtitle">Recruitment workspace</div>',
            unsafe_allow_html=True,
        )
        st.markdown("**Workspace mode**")
        demo_mode = st.toggle(
            "Synthetic demo data",
            value=st.session_state["demo_mode"],
            key="demo_mode",
            help="When on, the workspace uses only fictional demonstration candidates.",
        )
        st.markdown(
            f'<span class="mode-pill">{"Demo workspace" if demo_mode else "Live workspace"}</span>',
            unsafe_allow_html=True,
        )
        st.markdown("---")
        for anchor, label in (
            ("overview", "Overview"),
            ("jobs", "Jobs"),
            ("screening", "Screen resumes"),
            ("applications", "Applications"),
            ("insights", "Insights"),
            ("history", "History & reports"),
        ):
            st.markdown(
                f'<a href="#{anchor}" style="display:block;padding:7px 4px;color:#EAE3F6;'
                f'text-decoration:none;font-size:.92rem">◦&nbsp;&nbsp;{label}</a>',
                unsafe_allow_html=True,
            )
        st.markdown("---")
        st.caption("Local screening • No hiring decisions automated")

    st.markdown(
        '<span class="topline">✦ &nbsp;TALENT ACQUISITION · LOCAL WORKSPACE</span>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="hero-title">Recruitment, with more signal.</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="hero-copy">Manage roles, review applications, and surface job-relevant evidence in one private workspace.</div>',
        unsafe_allow_html=True,
    )
    if st.session_state.get("flash_notice"):
        st.success(st.session_state.pop("flash_notice"))
    st.markdown(
        '<div class="privacy-note"><b>Privacy by design:</b> resume files are processed in memory. '
        'The local workspace stores extracted profile details and screening results, not original files or full resume text. '
        'Names and contact information are display-only and do not affect match scores.</div>',
        unsafe_allow_html=True,
    )

    jobs = store.list_jobs()
    if not demo_mode:
        st.session_state["uploaded_results"] = _real_applications(store, jobs)
    applications = _display_applications(demo_mode, store, jobs)
    valid_scores = [
        row for row in applications
        if row.get("overall_score") is not None and not row.get("needs_rescreening")
    ]
    active_candidate_ids = {row["candidate_id"] for row in applications}
    required_coverage = [
        row.get("required_coverage") for row in valid_scores
        if row.get("required_coverage") is not None
    ]
    overview = store.summary()
    if demo_mode:
        overview = {
            "total_resumes": len(active_candidate_ids),
            "total_candidates": len(active_candidate_ids),
            "total_jobs": len(jobs),
            "open_jobs": sum(job["status"] == "Open" for job in jobs),
            "closed_jobs": sum(job["status"] == "Closed" for job in jobs),
            "total_applications": len(applications),
            "shortlisted_candidates": len(
                {
                    row["candidate_id"]
                    for row in applications
                    if row.get("shortlisted")
                }
            ),
            "pending_applications": sum(
                row.get("status") in ("Received", "Under Review")
                for row in applications
            ),
        }

    st.markdown('<div id="overview"></div>', unsafe_allow_html=True)
    st.markdown("## Overview")
    st.caption("A live view of your current recruitment workspace.")
    if demo_mode:
        mode_note = "Synthetic demo candidates and calculated results are illustrative only."
    else:
        mode_note = "Live mode shows only locally stored uploaded candidates. No demo candidates are included."
    st.info(mode_note, icon="ℹ️")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total unique resumes", overview["total_resumes"])
    m2.metric("Total unique candidates", overview["total_candidates"])
    m3.metric("Total jobs", overview["total_jobs"])
    m4.metric("Open jobs", overview["open_jobs"])
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Closed jobs", overview["closed_jobs"])
    m2.metric("Total applications", overview["total_applications"])
    m3.metric("Shortlisted candidates", overview["shortlisted_candidates"])
    m4.metric("Pending applications", overview["pending_applications"])
    m1, m2 = st.columns(2)
    m1.metric(
        "Average match score",
        f"{sum(row['overall_score'] for row in valid_scores) / len(valid_scores):.1f}%"
        if valid_scores else "—",
    )
    m2.metric(
        "Required skill coverage",
        f"{100 * sum(required_coverage) / len(required_coverage):.1f}%"
        if required_coverage else "—",
    )
    if st.session_state.get("last_screening_notice"):
        st.success(st.session_state.pop("last_screening_notice"))

    with st.container(border=True):
        _job_management(store, jobs, applications)

    st.markdown('<div id="screening"></div>', unsafe_allow_html=True)
    st.markdown("## Screen resumes")
    st.markdown(
        '<div class="section-copy">Select an open role or create a custom job description, then upload one or more resumes.</div>',
        unsafe_allow_html=True,
    )
    left, right = st.columns([1.03, 1])
    with left:
        with st.container(border=True):
            st.markdown("### Resume intake")
            st.caption("PDF, DOCX and TXT · 10 MB per file · files are not saved to disk")
            uploaded_files = st.file_uploader(
                "Choose resumes",
                type=["pdf", "docx", "txt"],
                accept_multiple_files=True,
                key="resume_uploader",
                help="Upload one or more resumes. Duplicate filenames are handled as separate files.",
            )
            file_options: list[str] = []
            file_by_label: dict[str, Any] = {}
            duplicate_counts: dict[str, int] = {}
            for file in uploaded_files or []:
                duplicate_counts[file.name] = duplicate_counts.get(file.name, 0) + 1
                label = f"{file.name} · {duplicate_counts[file.name]}"
                file_options.append(label)
                file_by_label[label] = file
            current_batch = hashlib.sha256(
                "|".join(
                    f"{label}:{hashlib.sha256(file.getvalue()).hexdigest()}"
                    for label, file in file_by_label.items()
                ).encode("utf-8")
            ).hexdigest()
            if current_batch != st.session_state.get("upload_batch_signature"):
                st.session_state["upload_batch_signature"] = current_batch
                st.session_state["upload_selection"] = file_options
            selected_labels = st.multiselect(
                "Resumes to screen",
                options=file_options,
                key="upload_selection",
                help="Unselect any files you do not want to include in this run.",
            )
            if file_options:
                st.caption(
                    f"{len(file_options)} file(s) uploaded · "
                    f"{sum(len(file_by_label[label].getvalue()) for label in file_options) / 1024:.1f} KB total"
                )
            clear_col, _ = st.columns([1, 2])
            with clear_col:
                clear_uploads = st.button(
                    "Clear uploaded resumes",
                    disabled=not applications and not store.summary()["total_candidates"],
                    key="clear_uploaded_resumes",
                    on_click=_clear_uploaded_candidate_data,
                    help="Clears locally stored applicant profiles and screening results, but keeps job postings.",
                )
                if st.session_state.get("clear_notice"):
                    st.success(st.session_state.pop("clear_notice"))

    open_jobs = [job for job in jobs if job["status"] == "Open"]
    with right:
        with st.container(border=True):
            st.markdown("### Role requirements")
            selection = _current_job_settings(store, open_jobs)
            if selection is None:
                active_job = None
                job_profile = None
                custom_mode = True
            else:
                active_job, inferred_profile, custom_mode = selection
                st.text_area(
                    "Job description",
                    key="job_description_input",
                    height=160,
                    placeholder="Paste the job description here.",
                )
                description = st.session_state.get("job_description_input", "")
                inferred_profile = parse_job_description(description)
                if st.session_state.get("_inferred_description") != description:
                    st.session_state["required_skill_input"] = inferred_profile.required_skills
                    st.session_state["preferred_skill_input"] = inferred_profile.preferred_skills
                    st.session_state["minimum_experience_input"] = (
                        float(inferred_profile.minimum_experience_years or 0)
                    )
                    st.session_state["_inferred_description"] = description
                skill_col1, skill_col2 = st.columns(2)
                required = skill_col1.multiselect(
                    "Required skills",
                    options=ALL_SKILLS,
                    key="required_skill_input",
                    help="Review and edit these before screening.",
                )
                preferred = skill_col2.multiselect(
                    "Preferred skills",
                    options=ALL_SKILLS,
                    key="preferred_skill_input",
                    help="Review and edit these before screening.",
                )
                min_col, education_col = st.columns(2)
                minimum_experience = min_col.number_input(
                    "Minimum experience (years)",
                    min_value=0.0,
                    step=0.5,
                    key="minimum_experience_input",
                )
                education_requirement = education_col.text_input(
                    "Education requirement",
                    key="education_input",
                    placeholder="Optional",
                )
                job_profile = parse_job_description(
                    description,
                    required,
                    preferred,
                    minimum_experience if minimum_experience > 0 else None,
                )
                if custom_mode:
                    active_job = {
                        **active_job,
                        "title": st.session_state.get("custom_job_title", "").strip()
                        or active_job.get("title", "Custom screening role"),
                        "description": description,
                        "required_skills": required,
                        "preferred_skills": preferred,
                        "minimum_experience_years": minimum_experience or None,
                        "required_education": education_requirement,
                        "status": "Open",
                    }
                else:
                    active_job = {
                        **active_job,
                        "description": description,
                        "required_skills": required,
                        "preferred_skills": preferred,
                        "minimum_experience_years": minimum_experience or None,
                        "required_education": education_requirement,
                    }
                st.markdown("**Required**")
                _chips(required)
                st.markdown("**Preferred**")
                _chips(preferred, "pink")

    process_col, status_col = st.columns([1, 2])
    with process_col:
        run_screening = st.button(
            "✦  Run screening",
            type="primary",
            width="stretch",
            disabled=active_job is None or job_profile is None,
            key="run_screening",
        )
    with status_col:
        if demo_mode:
            st.caption("Demo mode calculates scores for the synthetic profiles above; uploaded resumes are not mixed into demo results.")
        else:
            st.caption("Each uploaded resume is matched independently against the selected role. Parse errors do not trigger demo fallback.")

    if run_screening:
        if demo_mode:
            st.warning("Turn off Synthetic demo data to screen real uploaded resumes.")
        elif not selected_labels:
            st.error("Upload and select at least one PDF, DOCX, or TXT resume.")
        elif active_job is None or job_profile is None:
            st.error("Select an open job or enter a custom job description.")
        else:
            try:
                active_job = _create_or_update_screening_job(
                    store,
                    active_job,
                    custom_mode,
                    active_job["title"],
                    active_job.get("department", "General"),
                    active_job["description"],
                    active_job.get("required_skills", []),
                    active_job.get("preferred_skills", []),
                    active_job.get("minimum_experience_years") or 0,
                    active_job.get("required_education", ""),
                )
                st.session_state["uploaded_results"] = _real_applications(
                    store, store.list_jobs()
                )
                job_profile = _job_profile(active_job)
                payload_fingerprints = [
                    hashlib.sha256(file_by_label[label].getvalue()).hexdigest()
                    for label in selected_labels
                ]
                analysis_key = hashlib.sha256(
                    (active_job["job_id"] + "|" + _job_fingerprint(active_job) + "|".join(payload_fingerprints)).encode()
                ).hexdigest()
                if analysis_key == st.session_state.get("last_analysis_key"):
                    st.info("These exact resumes were already screened for this version of the job.")
                else:
                    st.session_state["upload_errors"] = []
                    progress = st.progress(0.0)
                    saved_ids = []
                    errors = []
                    for index, label in enumerate(selected_labels):
                        upload = file_by_label[label]
                        raw = upload.getvalue()
                        try:
                            if len(raw) > MAX_RESUME_BYTES:
                                raise ResumeParseError("The file exceeds the 10 MB upload limit.")
                            profile = parse_resume(upload.name, raw)
                            candidate, payload = _record_result(profile, active_job, job_profile)
                            payload["result"]["job_fingerprint"] = _job_fingerprint(active_job)
                            payload["content_hash"] = hashlib.sha256(raw).hexdigest()
                            saved = store.save_application(
                                candidate=candidate,
                                job_id=active_job["job_id"],
                                resume={key: payload[key] for key in (
                                    "filename",
                                    "skills",
                                    "sections",
                                    "experience_years",
                                    "quality_checks",
                                    "content_hash",
                                )},
                                result=payload["result"],
                            )
                            saved_ids.append(saved["application_id"])
                        except ResumeParseError as exc:
                            errors.append(f"{upload.name}: {exc}")
                        except (ValueError, OSError) as exc:
                            errors.append(f"{upload.name}: {exc}")
                        progress.progress((index + 1) / len(selected_labels))
                    progress.empty()
                    records = store.list_applications(job_id=active_job["job_id"])
                    saved_set = set(saved_ids)
                    screened = []
                    for record in records:
                        if record["application_id"] not in saved_set:
                            continue
                        row_result = record["screening_result"]
                        screened.append({**row_result, **record, "overall_score": row_result["overall_score"]})
                    screened.sort(
                        key=lambda row: (-float(row["overall_score"]), row["candidate_id"])
                    )
                    st.session_state["uploaded_results"] = _real_applications(
                        store, store.list_jobs()
                    )
                    st.session_state["last_analysis_application_ids"] = saved_ids
                    st.session_state["last_analysis_key"] = analysis_key
                    st.session_state["upload_errors"] = errors
                    if screened:
                        store.record_activity(
                            "Screening run completed",
                            active_job["job_id"],
                            active_job["title"],
                            application_count=len(screened),
                            top_score=max(row["overall_score"] for row in screened),
                        )
                        st.session_state["_prefer_application_job_id"] = active_job["job_id"]
                    if screened:
                        st.session_state["last_screening_notice"] = (
                            f"Screened {len(screened)} resume(s) for {active_job['title']}."
                        )
                    if errors:
                        st.warning("Some resumes could not be processed:")
                        for error in errors:
                            st.error(error)
                    if not screened and errors:
                        st.info("No candidates were created because all selected files failed parsing.")
                    if screened:
                        st.rerun()
            except (ValueError, RuntimeError) as exc:
                st.error(str(exc))

    if st.session_state["upload_errors"] and not run_screening:
        with st.expander("Recent upload errors", expanded=True):
            for error in st.session_state["upload_errors"]:
                st.error(error)
    if st.session_state["uploaded_results"] and not demo_mode:
        st.success(
            f"{len(st.session_state['uploaded_results'])} uploaded candidate result(s) are available in this session."
        )

    st.markdown('<div id="applications"></div>', unsafe_allow_html=True)
    st.markdown("## Applications")
    st.caption("Filter the active workspace, compare profiles, and manage each candidate's pipeline status.")
    application_rows = _display_applications(demo_mode, store, store.list_jobs())
    st.markdown("### Applications by job")
    job_application_counts: dict[str, int] = {}
    for application in application_rows:
        job_application_counts[application["job_id"]] = (
            job_application_counts.get(application["job_id"], 0) + 1
        )
    job_options = {
        f"{job['title']} · {job['job_id']}": job["job_id"]
        for job in sorted(
            store.list_jobs(),
            key=lambda job: (
                -job_application_counts.get(job["job_id"], 0),
                job["title"].casefold(),
            ),
        )
    }
    if job_options:
        preferred_job_id = st.session_state.pop("_prefer_application_job_id", None)
        if preferred_job_id:
            preferred_label = next(
                (
                    label for label, job_id in job_options.items()
                    if job_id == preferred_job_id
                ),
                None,
            )
            if preferred_label:
                st.session_state["applications_by_job"] = preferred_label
        selected_job_label = st.selectbox(
            "View applications for",
            list(job_options),
            key="applications_by_job",
        )
        selected_application_rows = sorted(
            (
                row for row in application_rows
                if row["job_id"] == job_options[selected_job_label]
            ),
            key=lambda row: (row.get("applied_at", ""), row.get("candidate_id", "")),
            reverse=True,
        )
        if selected_application_rows:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Candidate": row.get("name", "Not detected"),
                            "Candidate ID": row["candidate_id"],
                            "Resume": row.get("filename", "Not detected"),
                            "Match": (
                                f"{row['overall_score']:.1f}%"
                                if row.get("overall_score") is not None
                                else "Needs re-screening"
                            ),
                            "Applied": row.get("applied_at", "Not detected"),
                            "Status": row.get("status", "Received"),
                        }
                        for row in selected_application_rows
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
        else:
            st.info("No applications are recorded for this job in the selected workspace.")
    else:
        st.info("Create a job before reviewing applications.")
    job_filter_options = ["All"] + sorted(
        {row["job_title"] for row in application_rows if row.get("job_title")}
    )
    filter_cols = st.columns(3)
    query = filter_cols[0].text_input("Search candidates", key="candidate_search")
    selected_job_title = filter_cols[1].selectbox("Job", job_filter_options, key="candidate_job_filter")
    minimum_score_filter = filter_cols[2].slider(
        "Minimum score", min_value=0, max_value=100, value=0, key="candidate_min_score"
    )
    filter_cols2 = st.columns(3)
    status_filter = filter_cols2[0].multiselect(
        "Application status", APPLICATION_STATUSES, key="candidate_status_filter"
    )
    fit_filter = filter_cols2[1].multiselect(
        "Fit category",
        ["Excellent Match", "Good Match", "Moderate Match", "Low Match"],
        key="candidate_fit_filter",
    )
    skill_filter = filter_cols2[2].multiselect(
        "Candidate has all selected skills",
        ALL_SKILLS,
        key="candidate_skill_filter",
    )
    filter_cols3 = st.columns(2)
    minimum_experience_filter = filter_cols3[0].number_input(
        "Minimum experience (years)",
        min_value=0.0,
        step=0.5,
        key="candidate_experience_filter",
    )
    sort_filter = filter_cols3[1].selectbox(
        "Sort applications by",
        ["Highest match score", "Most recent"],
        key="candidate_sort_filter",
    )
    filtered_source = [
        row for row in application_rows
        if not row.get("needs_rescreening")
        and (selected_job_title == "All" or row.get("job_title") == selected_job_title)
        and (
            minimum_experience_filter <= 0
            or (
                row.get("experience_years") is not None
                and row["experience_years"] >= minimum_experience_filter
            )
        )
    ]
    filtered = filter_applications(
        filtered_source,
        search=query,
        minimum_score=minimum_score_filter,
        fit_categories=fit_filter,
        statuses=status_filter,
        skills=skill_filter,
        sort_by="date" if sort_filter == "Most recent" else "score",
    )
    if application_rows and all(row.get("needs_rescreening") for row in application_rows):
        st.warning("Existing results need re-screening because their job criteria changed.")
    if filtered:
        ranking_rows = rank_candidates(filtered)
        ranked_display = pd.DataFrame(
            [
                {
                    "Rank": rank,
                    "Candidate": row.get("name", "Not detected"),
                    "Role": row.get("job_title", ""),
                    "Match": f"{row['overall_score']:.1f}%",
                    "Fit": row.get("fit_category", fit_category(row["overall_score"])),
                    "Required matched": f"{len(row.get('matched_required_skills', []))}/{len(row.get('matched_required_skills', [])) + len(row.get('missing_required_skills', []))}",
                    "Missing required": len(row.get("missing_required_skills", [])),
                    "Status": row.get("status", "Received"),
                    "Shortlisted": "Yes" if row.get("shortlisted") else "No",
                }
                for rank, row in enumerate(ranking_rows, start=1)
            ]
        )
        st.dataframe(ranked_display, width="stretch", hide_index=True)
        exp, pdf_exp = st.columns([1, 1])
        with exp:
            st.download_button(
                "Download filtered rankings (CSV)",
                data=rankings_to_csv(ranking_rows),
                file_name="talentiq-candidate-rankings.csv",
                mime="text/csv",
                key="download_rankings_csv",
            )
        if len(ranking_rows) >= 2:
            with pdf_exp:
                st.caption("Candidate PDF reports are available in Candidate details.")

        with st.expander("Compare candidates"):
            compare_labels = {
                f"{row.get('name', 'Not detected')} · {row['candidate_id']}": row
                for row in ranking_rows
            }
            chosen_labels = st.multiselect(
                "Select two or more candidates",
                list(compare_labels),
                max_selections=5,
                key="candidate_compare",
            )
            if len(chosen_labels) >= 2:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Candidate": compare_labels[label]["name"],
                                "Score": compare_labels[label]["overall_score"],
                                "Fit": compare_labels[label]["fit_category"],
                                "Required matched": ", ".join(compare_labels[label].get("matched_required_skills", [])),
                                "Required gaps": ", ".join(compare_labels[label].get("missing_required_skills", [])),
                                "Preferred matched": ", ".join(compare_labels[label].get("matched_preferred_skills", [])),
                            }
                            for label in chosen_labels
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )

        with st.expander("Candidate details and application actions", expanded=False):
            detail_options = {
                f"{row.get('name', 'Not detected')} · {row['job_title']} · {row['candidate_id']}": row
                for row in ranking_rows
            }
            selected_detail = st.selectbox(
                "Candidate profile",
                list(detail_options),
                key="selected_candidate_detail",
            )
            _render_candidate_details(detail_options[selected_detail], store, demo_mode)
    else:
        st.info(
            "No candidate applications are available yet. Turn on Synthetic demo data to explore fictional candidates, "
            "or screen resumes above."
        )

    st.markdown('<div id="insights"></div>', unsafe_allow_html=True)
    st.markdown("## Insights")
    st.caption("Role-fit evidence and pipeline patterns. Scores are not hiring probabilities or automatic decisions.")
    score_rows = [
        row for row in application_rows
        if row.get("overall_score") is not None and not row.get("needs_rescreening")
    ]
    chart1, chart2 = st.columns(2)
    with chart1:
        st.pyplot(score_distribution(score_rows), width="stretch")
        plt.close("all")
    with chart2:
        st.pyplot(skill_gap_chart(score_rows), width="stretch")
        plt.close("all")
    chart3, chart4 = st.columns(2)
    with chart3:
        st.pyplot(applications_by_job_chart(application_rows), width="stretch")
        plt.close("all")
    with chart4:
        st.pyplot(application_status_chart(application_rows), width="stretch")
        plt.close("all")

    with st.expander("Model, evaluation and data-quality insights"):
        st.markdown("### Matching methodology")
        st.write(
            "Required-skill coverage (60%), preferred-skill coverage (20%), and TF-IDF cosine text similarity (20%). "
            "Unavailable skill components are safely renormalized. Names, contact details, and sensitive attributes "
            "are excluded from scoring."
        )
        st.markdown("### Synthetic benchmark")
        st.warning("Illustrative synthetic benchmark only. These metrics do not establish real-world hiring accuracy.")
        st.dataframe(
            pd.DataFrame(_synthetic_benchmark_summary()),
            hide_index=True,
            width="stretch",
        )
        if score_rows:
            quality_rows = [
                {
                    "Candidate": row.get("name", "Not detected"),
                    "Missing contact": not bool(row.get("email") and row.get("email") != "Not detected")
                    or not bool(row.get("phone") and row.get("phone") != "Not detected"),
                    "Brief extraction": bool(row.get("quality_checks", {}).get("is_brief")),
                    "Education detected": bool(row.get("sections", {}).get("education")),
                    "Projects detected": bool(row.get("sections", {}).get("projects")),
                }
                for row in score_rows
            ]
            st.markdown("### Resume completeness observations (not scored)")
            st.dataframe(pd.DataFrame(quality_rows), hide_index=True, width="stretch")
        with st.expander("How to interpret this score"):
            st.write(
                "A match score is a transparent estimate of alignment with the selected job text and skills. "
                "It is not a probability, a ranking of human worth, or a recommendation to reject. "
                "Recruiters must review source documents and make decisions using fair, job-related criteria."
            )

    st.markdown('<div id="history"></div>', unsafe_allow_html=True)
    st.markdown("## History & reports")
    st.caption("Job, screening, status, shortlist, and clear-data events persist locally without candidate contact details.")
    history = store.list_activity()
    if history:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Time (UTC)": item["created_at"],
                        "Activity": item["event"],
                        "Applications": item.get("application_count", 0),
                        "Role": item.get("job_title", ""),
                        "Top match": (
                            f"{item['top_score']:.1f}%"
                            if item.get("top_score") is not None else "—"
                        ),
                    }
                    for item in history
                ]
            ),
            width="stretch",
            hide_index=True,
        )
    else:
        st.info("Screening activity from this session will appear here.")
    if filtered:
        report_job = selected_job_title if selected_job_title != "All" else "All selected roles"
        report_col1, report_col2 = st.columns(2)
        report_col1.download_button(
            "Download current screening CSV",
            data=rankings_to_csv(filtered),
            file_name="talentiq-screening-report.csv",
            mime="text/csv",
            key="download_report_csv",
        )
        report_col2.download_button(
            "Download current screening PDF",
            data=screening_report_pdf(filtered, report_job),
            file_name="talentiq-screening-report.pdf",
            mime="application/pdf",
            key="download_report_pdf",
        )
    st.markdown(
        '<div class="small-note" style="text-align:center;padding:22px 0 10px">'
        "TalentIQ · Local-first candidate screening · Synthetic examples are fictional and illustrative</div>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
