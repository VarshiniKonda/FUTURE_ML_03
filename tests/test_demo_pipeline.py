from src.resume_screening.demo_data import load_demo_candidates, load_demo_jobs
from src.resume_screening.job_description import parse_job_description
from src.resume_screening.matching import match_candidate
from src.resume_screening.ranking import rank_candidates
from src.resume_screening.skills import extract_skills


def test_demo_dataset_has_twenty_candidates_and_three_roles():
    assert len(load_demo_candidates()) >= 20
    assert len(load_demo_jobs()) >= 3


def test_demo_candidates_can_be_matched_and_ranked():
    candidates = load_demo_candidates()
    demo_job = load_demo_jobs()[0]
    job = parse_job_description(
        demo_job["description"],
        demo_job["required_skills"],
        demo_job["preferred_skills"],
        demo_job["minimum_experience_years"],
    )
    ranked = rank_candidates(
        [
            match_candidate(
                candidate["candidate_id"],
                candidate["text"],
                extract_skills(candidate["text"]),
                job,
                candidate["experience_years"],
            )
            for candidate in candidates
        ]
    )
    assert len(ranked) == len(candidates)
    assert ranked[0]["overall_score"] >= ranked[-1]["overall_score"]
