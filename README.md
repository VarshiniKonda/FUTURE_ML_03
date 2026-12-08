# TalentIQ – AI Resume Screening & Recruitment Management System

Future Interns – Machine Learning Task 3

## Overview

TalentIQ is an AI-powered resume screening and recruitment management system. It analyzes resumes, matches candidates with job descriptions, ranks candidates, and identifies skill gaps using machine learning and natural language processing techniques.

## Features

- Upload resumes in PDF, DOCX, and TXT formats.
- Extract candidate details, skills, education, and experience.
- Match resumes with job descriptions.
- Calculate candidate matching scores.
- Identify matched and missing skills.
- Rank candidates based on matching scores.
- Manage job openings and application statuses.
- View recruitment statistics and visualizations.
- Generate CSV and PDF reports.
- Includes synthetic demo candidates and job descriptions.

## Technologies Used

- Python
- Streamlit
- Pandas and NumPy
- Scikit-learn
- TF-IDF and Cosine Similarity
- PyPDF
- python-docx
- Matplotlib and Seaborn
- SQLite
- Pytest

## Matching Method

Candidate matching uses the following weighted approach:

- Required Skills – 60%
- Preferred Skills – 20%
- Resume and Job Description Similarity – 20%

The matching score supports candidate screening and does not replace human recruitment decisions.

## Installation

```bash
git clone https://github.com/VarshiniKonda/FUTURE_ML_03.git
cd FUTURE_ML_03

python -m venv .venv
```

Activate the virtual environment:

Windows:
```bash
.venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## Run the Application

```bash
python -m streamlit run app.py
```

Open `http://localhost:8501` in your browser.

## Testing

```bash
pytest -q
```

## Data Storage and Privacy

- Original uploaded resume files are not permanently stored.
- Extracted candidate details, screening results, and application records are stored locally in an SQLite database.
- The local database is not encrypted.
- The application does not include authentication or tenant isolation.
- The "Clear uploaded resumes" option deletes all locally stored applicant and screening records while retaining job postings.

Use synthetic data for demonstrations. Do not use real candidate information in an unsecured or shared environment.

## Limitations

- Resume information extraction is heuristic-based.
- OCR for scanned resumes is not implemented.
- Candidate matching scores are indicative and require human review.
- The application is intended for local internship demonstration, not production recruitment use.

## Author

Varshini Konda

GitHub: https://github.com/VarshiniKonda
