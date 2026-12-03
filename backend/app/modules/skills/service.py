"""Skill vocabulary: lookup (name, slug, or alias), search, and idempotent seeding."""

import json
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.exceptions import UnprocessableError
from app.modules.skills import repository
from app.modules.skills.models import Skill, SkillAlias
from app.modules.skills.schemas import SkillSeed

SEED_FILE = Path(__file__).resolve().parents[3] / "data" / "skills.json"


def normalize_skill_text(text: str) -> str:
    """'  Node.JS ' → 'node.js'. Same rule for user input, slugs lookups, and aliases."""
    return " ".join(text.split()).lower()


def find_skill(db: Session, text: str) -> Skill | None:
    normalized = normalize_skill_text(text)
    return repository.find_exact(db, normalized) if normalized else None


def resolve_skill(db: Session, text: str) -> Skill:
    """Like find_skill, but raises a 422 the API can show to the user."""
    skill = find_skill(db, text)
    if skill is None:
        raise UnprocessableError(
            f"Unknown skill '{text.strip()[:100]}'. Search GET /api/v1/skills for supported names.",
            code="unknown_skill",
        )
    return skill


def search_skills(
    db: Session, query: str | None = None, category: str | None = None, limit: int = 20
) -> list[Skill]:
    pattern = None
    if query and (normalized := normalize_skill_text(query)):
        # Escape LIKE wildcards so user input is matched literally.
        pattern = normalized.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return repository.search(db, pattern, category, limit)


def vocabulary(db: Session) -> list[tuple[str, str, tuple[str, ...]]]:
    """(slug, name, aliases) for every skill: used for matching skills in free text."""
    return [
        (skill.slug, skill.name, tuple(sorted(a.alias for a in skill.aliases)))
        for skill in repository.all_with_aliases(db)
    ]


# --- seeding ---------------------------------------------------------------------------------


@dataclass
class SeedResult:
    skills_created: int = 0
    skills_updated: int = 0
    aliases_created: int = 0


def load_seed_file(path: Path = SEED_FILE) -> list[SkillSeed]:
    return [SkillSeed.model_validate(item) for item in json.loads(path.read_text("utf-8"))]


def seed_skills(db: Session, entries: list[SkillSeed]) -> SeedResult:
    """Insert or update skills by slug and add missing aliases. Safe to run repeatedly.

    Never deletes anything (skills may be referenced by profiles and jobs).
    """
    result = SeedResult()
    for entry in entries:
        skill = repository.get_by_slug(db, entry.slug)
        if skill is None:
            skill = Skill(name=entry.name, slug=entry.slug, category=entry.category)
            db.add(skill)
            result.skills_created += 1
        elif (skill.name, skill.category) != (entry.name, entry.category):
            skill.name, skill.category = entry.name, entry.category
            result.skills_updated += 1
        db.flush()

        for raw_alias in entry.aliases:
            alias = normalize_skill_text(raw_alias)
            existing = repository.get_alias(db, alias)
            if existing is None:
                db.add(SkillAlias(skill_id=skill.id, alias=alias))
                result.aliases_created += 1
            elif existing.skill_id != skill.id:
                raise ValueError(f"Alias {alias!r} already belongs to another skill")
        db.flush()
    db.commit()
    return result


def names_by_slug(db: Session) -> dict[str, str]:
    """Display name for every skill slug in the vocabulary."""
    return repository.names_by_slug(db)
