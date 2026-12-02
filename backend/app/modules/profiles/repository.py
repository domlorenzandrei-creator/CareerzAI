"""Database access for candidate profiles and their skills.

ISOLATION RULE: every function that reads or changes user-owned rows takes `user_id` and
filters by it in SQL. There is no "get profile skill by id" without the owner check.
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, joinedload, selectinload

from app.modules.profiles.models import CandidateProfile, ProfileEmbedding, ProfileSkill
from app.modules.skills.models import Skill


def get_profile(db: Session, user_id: uuid.UUID) -> CandidateProfile | None:
    stmt = (
        select(CandidateProfile)
        .where(CandidateProfile.user_id == user_id)
        .options(selectinload(CandidateProfile.skills).joinedload(ProfileSkill.skill))
        .execution_options(populate_existing=True)  # always return fresh state after writes
    )
    return db.scalar(stmt)


def get_profile_id(db: Session, user_id: uuid.UUID) -> uuid.UUID | None:
    return db.scalar(select(CandidateProfile.id).where(CandidateProfile.user_id == user_id))


def list_skills(db: Session, user_id: uuid.UUID) -> list[ProfileSkill]:
    stmt = (
        select(ProfileSkill)
        .join(CandidateProfile, ProfileSkill.profile_id == CandidateProfile.id)
        .join(Skill, ProfileSkill.skill_id == Skill.id)
        .where(CandidateProfile.user_id == user_id)
        .options(joinedload(ProfileSkill.skill))
        .order_by(Skill.name)
    )
    return list(db.scalars(stmt))


def get_owned_skill(
    db: Session, user_id: uuid.UUID, profile_skill_id: uuid.UUID
) -> ProfileSkill | None:
    """The entry only if it belongs to `user_id`; another user's entry looks like 'not found'."""
    stmt = (
        select(ProfileSkill)
        .join(CandidateProfile, ProfileSkill.profile_id == CandidateProfile.id)
        .where(ProfileSkill.id == profile_skill_id, CandidateProfile.user_id == user_id)
        .options(joinedload(ProfileSkill.skill))
    )
    return db.scalar(stmt)


def has_skill(db: Session, profile_id: uuid.UUID, skill_id: uuid.UUID) -> bool:
    stmt = select(ProfileSkill.id).where(
        ProfileSkill.profile_id == profile_id, ProfileSkill.skill_id == skill_id
    )
    return db.scalar(stmt) is not None


def get_embedding(db: Session, profile_id: uuid.UUID, model: str) -> ProfileEmbedding | None:
    stmt = select(ProfileEmbedding).where(
        ProfileEmbedding.profile_id == profile_id, ProfileEmbedding.model == model
    )
    return db.scalar(stmt)


def upsert_embedding(
    db: Session, profile_id: uuid.UUID, model: str, digest: str, vector: list[float]
) -> None:
    stmt = pg_insert(ProfileEmbedding).values(
        profile_id=profile_id, model=model, content_hash=digest, embedding=vector
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["profile_id", "model"],
        set_={
            "content_hash": stmt.excluded.content_hash,
            "embedding": stmt.excluded.embedding,
            "updated_at": func.now(),
        },
    )
    db.execute(stmt)


def count_skills(db: Session, profile_id: uuid.UUID) -> int:
    stmt = (
        select(func.count()).select_from(ProfileSkill).where(ProfileSkill.profile_id == profile_id)
    )
    return db.scalar(stmt) or 0
