# Resume and Candidate Screening System

**Future Interns – Machine Learning Internship Task 3**

## Overview

A local-first recruitment workspace for creating job postings, reviewing resume applications, ranking role fit, managing shortlists, and exporting candidate reports. It uses lightweight classical machine learning and runs on CPU.

## Problem statement

Recruiters need a consistent way to organize openings and review many resumes against a role's requirements. TalentIQ stores job and application metadata in a local SQLite database and provides structured evidence and repeatable comparisons; it does not make hiring decisions or automatically reject candidates.

## Features

- PDF, DOCX, and TXT text extraction, normalization, profile fields, and section detection.
- Boundary-aware taxonomy matching with common aliases.
- Required/preferred skills inferred from job descriptions and editable before matching.
- Explainable 60/20/20 weighted score: required skill coverage, preferred skill coverage, and TF-IDF cosine similarity.
- Deterministic ranking, matched/missing skills, candidate details, gap visualizations, and CSV export.
- Resume uploads processed in memory, including education, work experience, projects, certifications, and internships when detected. Original files and full resume text are not stored.
- A persistent local recruitment workspace for jobs, extracted candidate contact/profile metadata, application status, shortlist state, matching results, and activity history. Duplicate application records are upserted; exact resume submissions use a SHA-256 fingerprint for deduplication.
- Separate live and synthetic demo workspaces. Live is the default; fictional demo candidates appear only after Demo Mode is explicitly enabled.
- Job posting management, resume screening, candidate filters and comparison, status/shortlist actions, skill-gap analysis, history, CSV exports, and candidate or combined PDF reports.
- Reproducible Precision@K / NDCG@K evaluation on explicitly labeled synthetic examples.

## Technologies

Python, Pandas, NumPy, scikit-learn, TF-IDF, cosine similarity, pypdf, python-docx, Streamlit, Matplotlib, Seaborn, pytest.

## Project structure

```text
app.py
main.py
src/resume_screening/       Parsing, taxonomy, matching, recruitment store, assessment, reporting
data/demo/                  Synthetic resumes and labeled example jobs only
data/runtime/               Local SQLite database (ignored by Git)
outputs/reports/            Generated synthetic evaluation report
outputs/visualizations/     Generated synthetic evaluation chart
tests/                      Parser, matching, evaluation, demo, and upload workflow tests
requirements.txt
```

## Installation

From the project directory, create and activate a virtual environment, then install dependencies:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Python 3.10+ is recommended. No transformer weights, paid services, or external AI APIs are used.

## How to run

Start the dashboard:

```powershell
streamlit run app.py
```

Run the reproducible synthetic evaluation and save the report/chart:

```powershell
python main.py
```

Run tests:

```powershell
pytest -q
```

## How to use the dashboard

1. The dashboard opens in **Live workspace** with no synthetic candidates. Turn on **Synthetic demo data** in the sidebar only when you want to explore fictional examples.
2. Create or edit an opening in **Job management**, or choose an existing open role in **Screen resumes**. Paste/edit its job description and review the inferred required and preferred skills.
3. Upload one or more PDF, DOCX, or TXT resumes and choose **Run screening**. Invalid or unreadable files show an error; failures never fall back to demo candidates.
4. Review ranked applications, filter by role, score, fit, status, experience, or skills; compare candidates; update application status and shortlist decisions; inspect profile sections and skill gaps.
5. Download filtered rankings as CSV, candidate screening PDFs, or a combined screening PDF. **Clear uploaded resumes** removes locally stored applicant and screening records while retaining job postings.

The local database contains extracted contact/profile details, detected sections/skills, job definitions, application statuses, screening results, activity history, and stable SHA-256 fingerprints of uploaded files. It does not contain uploaded file bytes or full resume text. The fingerprint is not the resume itself, but it can identify a known file and should also be treated as sensitive.

Scores are role-fit indicators on a normalized 0–100 scale, **not probabilities of hiring success**. When one or more skill categories are empty, the active components are renormalized to 100%; if both skill lists are empty, text similarity alone is used.

## Evaluation approach

`main.py` applies the actual matching and ranking pipeline to the included synthetic candidates for three example roles. Relevance labels are explicitly included with each synthetic job, and Precision@K and NDCG@K are computed and saved in `outputs/reports/synthetic_evaluation.json`. A combined score chart is saved separately in `outputs/visualizations/`. These synthetic benchmark results are illustrative only and do not measure real-world hiring accuracy.

## Limitations

- Scanned/image-only PDFs are reported as unreadable; OCR is intentionally not enabled.
- Resume section and experience detection are heuristic and may miss varied layouts or phrasing.
- Skills are limited to the maintainable taxonomy in `src/resume_screening/skills.py`.
- TF-IDF and skill overlap provide simple, interpretable matching, not deep semantic understanding.
- Contact and name extraction is for display only. Names, contact details, and sensitive personal attributes are excluded from matching.
- Extracted applicant metadata and screening records persist locally in `data/runtime/talentiq.sqlite3` so they survive app restarts. They are not encrypted; use a device and account appropriate for sensitive data, and clear the records when no longer needed.
- The app has no authentication, authorization, tenant isolation, or database encryption. Keep it on a trusted local machine with OS disk encryption and access controls. Do not expose Streamlit to a public/shared network or use it for production recruiting until adding authentication, TLS, per-organization data isolation, encrypted backups, retention controls, and a security review.
- Resume section, experience, name, and education alignment detection are heuristic. Review original resumes before making any recruiting decision.

## License

MIT. See [LICENSE](LICENSE).

## Synthetic data notice

All 20 included candidate profiles, names, job descriptions, and relevance labels are fictional and synthetic. No real resumes, contact information, or personal data are included. Demo results and evaluation metrics are synthetic and illustrative.
