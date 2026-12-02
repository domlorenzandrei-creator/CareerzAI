"""Small, deterministic text helpers for role and location matching (no ML)."""

import re

from app.shared.enums import JobCategory

_PHRASES = (
    ("full-stack", "fullstack"),
    ("full stack", "fullstack"),
    ("front-end", "frontend"),
    ("front end", "frontend"),
    ("back-end", "backend"),
    ("back end", "backend"),
    ("machine learning", "ml"),
    ("site reliability", "sre"),
    ("help desk", "helpdesk"),
)
_SYNONYMS = {
    "developer": "engineer",
    "dev": "engineer",
    "programmer": "engineer",
    "swe": "engineer",
    "administrator": "admin",
    "sysadmin": "admin",
    "analytics": "analyst",
    "scientist": "science",
    "technician": "support",
    "cybersecurity": "security",
}
_STOPWORDS = {"and", "of", "the", "a", "an", "for", "with", "in", "to", "at", "on"}
_LEVEL_WORDS = {
    "junior", "jr", "senior", "sr", "lead", "principal", "staff", "intern", "internship",
    "trainee", "associate", "entry", "level", "mid", "head", "i", "ii", "iii",
}  # fmt: skip

# Words that indicate a job family even when the title doesn't contain them.
CATEGORY_KEYWORDS: dict[JobCategory, frozenset[str]] = {
    JobCategory.BACKEND: frozenset({"backend", "api", "server"}),
    JobCategory.FRONTEND: frozenset({"frontend", "ui", "web"}),
    JobCategory.FULLSTACK: frozenset({"fullstack", "web"}),
    JobCategory.DATA: frozenset({"data", "analyst", "bi", "intelligence"}),
    JobCategory.AI_ML: frozenset({"ml", "ai", "nlp", "science", "data"}),
    JobCategory.CYBERSECURITY: frozenset({"security", "soc", "penetration", "pentester"}),
    JobCategory.CLOUD_DEVOPS: frozenset({"devops", "cloud", "sre", "platform", "infrastructure"}),
    JobCategory.IT_SUPPORT: frozenset({"support", "helpdesk", "it", "admin", "systems"}),
    JobCategory.OTHER: frozenset(),
}


def role_tokens(text: str) -> frozenset[str]:
    """'Senior Back-End Developer (Python)' → {'backend', 'engineer', 'python'}."""
    lowered = text.lower()
    for phrase, replacement in _PHRASES:
        lowered = lowered.replace(phrase, replacement)
    words = re.findall(r"[a-z0-9+#.]+", lowered)
    tokens = set()
    for word in words:
        word = word.strip(".")
        if not word or word in _STOPWORDS or word in _LEVEL_WORDS:
            continue
        tokens.add(_SYNONYMS.get(word, word))
    return frozenset(tokens)


def location_parts(location: str) -> tuple[str, ...]:
    """'Makati, Philippines' → ('makati', 'philippines'). Order kept: city first."""
    return tuple(p for p in (part.strip().lower() for part in location.split(",")) if p)
