"""Maintainable canonical skill taxonomy with boundary-safe alias matching."""

from __future__ import annotations

import re

SKILL_TAXONOMY: dict[str, dict[str, tuple[str, ...]]] = {
    "Programming": {
        "Python": ("python",),
        "Java": ("java",),
        "C": ("c", "c language"),
        "C++": ("c++", "cpp"),
        "JavaScript": ("javascript", "js"),
    },
    "Web Development": {
        "HTML": ("html", "html5"),
        "CSS": ("css", "css3"),
        "React": ("react", "react.js", "reactjs"),
        "Django": ("django",),
        "Flask": ("flask",),
        "REST API": ("rest api", "restful api", "restful services"),
    },
    "Databases": {
        "SQL": ("sql", "structured query language"),
        "MySQL": ("mysql",),
        "PostgreSQL": ("postgresql", "postgres"),
        "MongoDB": ("mongodb", "mongo db"),
    },
    "Machine Learning": {
        "Scikit-learn": ("scikit-learn", "scikit learn", "sklearn"),
        "TensorFlow": ("tensorflow", "tensor flow"),
        "Keras": ("keras",),
        "PyTorch": ("pytorch", "py torch"),
        "NLP": ("nlp", "natural language processing"),
    },
    "Data Analytics": {
        "Pandas": ("pandas",),
        "NumPy": ("numpy", "num py"),
        "Matplotlib": ("matplotlib",),
        "Seaborn": ("seaborn",),
        "Excel": ("excel", "microsoft excel"),
        "Power BI": ("power bi", "powerbi"),
    },
    "Cloud and Tools": {
        "AWS": ("aws", "amazon web services"),
        "Azure": ("azure", "microsoft azure"),
        "Git": ("git",),
        "GitHub": ("github", "git hub"),
        "Docker": ("docker",),
    },
}

_ALIAS_TO_SKILL = {
    alias.casefold(): skill
    for category in SKILL_TAXONOMY.values()
    for skill, aliases in category.items()
    for alias in (skill, *aliases)
}


def _alias_pattern(alias: str) -> re.Pattern[str]:
    escaped = re.escape(alias).replace(r"\ ", r"\s+")
    if alias.casefold() == "c":
        return re.compile(r"(?<![A-Za-z0-9])c(?![A-Za-z0-9+#])", re.I)
    return re.compile(r"(?<![A-Za-z0-9])" + escaped + r"(?![A-Za-z0-9])", re.I)


def extract_skills(text: str, excluded_terms: list[str] | None = None) -> list[str]:
    """Return canonical skills, ordered by first occurrence and taxonomy order on ties."""
    if not text:
        return []
    text = re.sub(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", " ", text, flags=re.I)
    text = re.sub(
        r"(?<!\w)(?:\+\d{1,3}[\s().-]*)?(?:\(?\d{2,4}\)?[\s.-]*){2,4}\d{2,4}(?!\w)",
        " ",
        text,
    )
    for term in excluded_terms or []:
        if term and term.strip():
            text = re.sub(re.escape(term.strip()), " ", text, flags=re.I)
    positions: list[tuple[int, str]] = []
    for alias, skill in _ALIAS_TO_SKILL.items():
        match = _alias_pattern(alias).search(text)
        if match:
            positions.append((match.start(), skill))
    positions.sort(key=lambda item: (item[0], item[1]))
    result: list[str] = []
    seen: set[str] = set()
    for _, skill in positions:
        if skill not in seen:
            result.append(skill)
            seen.add(skill)
    return result


def skill_categories() -> dict[str, list[str]]:
    """Return a display-friendly copy of the taxonomy."""
    return {category: list(skills) for category, skills in SKILL_TAXONOMY.items()}


def canonicalize_skills(skills: list[str]) -> list[str]:
    """Canonicalize manually entered skill labels and discard unknown values."""
    canonical = []
    for item in skills:
        match = _ALIAS_TO_SKILL.get(item.strip().casefold())
        if match and match not in canonical:
            canonical.append(match)
    return canonical
