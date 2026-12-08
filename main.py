"""Run the reproducible synthetic evaluation and save its report and chart."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.resume_screening.demo_data import load_demo_candidates, load_demo_jobs
from src.resume_screening.evaluation import evaluate_rankings
from src.resume_screening.job_description import parse_job_description
from src.resume_screening.matching import match_candidate
from src.resume_screening.ranking import rank_candidates
from src.resume_screening.skills import extract_skills
from src.resume_screening.visualizations import score_distribution


def run_evaluation() -> dict:
    candidates = load_demo_candidates()
    reports = {}
    all_results = []
    for demo_job in load_demo_jobs():
        job = parse_job_description(
            demo_job["description"],
            demo_job["required_skills"],
            demo_job["preferred_skills"],
            demo_job["minimum_experience_years"],
        )
        results = rank_candidates(
            [
                {
                    **match_candidate(
                        candidate["candidate_id"],
                        candidate["text"],
                        extract_skills(candidate["text"], excluded_terms=[candidate["name"]]),
                        job,
                        candidate["experience_years"],
                        excluded_terms=[candidate["name"]],
                    ),
                    "name": candidate["name"],
                    "skills": extract_skills(candidate["text"], excluded_terms=[candidate["name"]]),
                }
                for candidate in candidates
            ]
        )
        ids = [row["candidate_id"] for row in results]
        k = min(5, len(ids))
        reports[demo_job["job_id"]] = {
            "title": demo_job["title"],
            **evaluate_rankings(ids, demo_job["relevance"], k),
            "synthetic_ground_truth_relevance": demo_job["relevance"],
        }
        all_results.extend(results)

    report = {
        "disclaimer": "Synthetic benchmark only; results do not establish real-world hiring accuracy.",
        "metrics": reports,
    }
    report_dir = ROOT / "outputs" / "reports"
    visualization_dir = ROOT / "outputs" / "visualizations"
    report_dir.mkdir(parents=True, exist_ok=True)
    visualization_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / "synthetic_evaluation.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    figure = score_distribution(all_results)
    figure.savefig(visualization_dir / "synthetic_score_distribution.png", dpi=150)
    print(f"Evaluation report: {report_path}")
    print(json.dumps(reports, indent=2))
    return report


if __name__ == "__main__":
    run_evaluation()
