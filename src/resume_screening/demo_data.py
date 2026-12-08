"""Load synthetic-only example candidates and job descriptions."""

from __future__ import annotations

import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "demo"


def load_demo_candidates() -> list[dict]:
    return json.loads((DATA_DIR / "candidates.json").read_text(encoding="utf-8"))


def load_demo_jobs() -> list[dict]:
    return json.loads((DATA_DIR / "jobs.json").read_text(encoding="utf-8"))
