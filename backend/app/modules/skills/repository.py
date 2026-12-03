"""Database access for the shared skill vocabulary (reference data, not user-owned)."""

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.modules.skills.models import Skill, SkillAlias


def find_exact(db: Session, normalized: str) -> Skill | None:
    """Match a normalised string against slug, then name, then alias (in that priority)."""
    priority = case(
        (Skill.slug == normalized, 0),
        (func.lower(Skill.name) == normalized, 1),
        else_=2,
    )
    stmt = (
        select(Skill)
        .outerjoin(SkillAlias, SkillAlias.skill_id == Skill.id)
        .where(
            or_(
                Skill.slug == normalized,
                func.lower(Skill.name) == normalized,
                SkillAlias.alias == normalized,
            )
        )
        .order_by(priority, Skill.name)
        .limit(1)
    )
    return db.scalar(stmt)


def search(db: Session, pattern: str | None, category: str | None, limit: int) -> list[Skill]:
    stmt = select(Skill).outerjoin(SkillAlias, SkillAlias.skill_id == Skill.id)
    if pattern:
        like = f"%{pattern}%"
        stmt = stmt.where(
            or_(
                Skill.name.ilike(like, escape="\\"),
                Skill.slug.ilike(like, escape="\\"),
                SkillAlias.alias.ilike(like, escape="\\"),
            )
        )
    if category:
        stmt = stmt.where(Skill.category == category)
    stmt = stmt.distinct().order_by(Skill.name).limit(limit)
    return list(db.scalars(stmt))


def all_with_aliases(db: Session) -> list[Skill]:
    stmt = select(Skill).options(selectinload(Skill.aliases)).order_by(Skill.slug)
    return list(db.scalars(stmt))


def get_by_slug(db: Session, slug: str) -> Skill | None:
    return db.scalar(select(Skill).where(Skill.slug == slug))


def get_alias(db: Session, alias: str) -> SkillAlias | None:
    return db.scalar(select(SkillAlias).where(SkillAlias.alias == alias))


def names_by_slug(db: Session) -> dict[str, str]:
    return {slug: name for slug, name in db.execute(select(Skill.slug, Skill.name))}
