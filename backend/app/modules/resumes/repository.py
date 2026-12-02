"""Database access for resumes. Every user-facing lookup is scoped by user_id."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.resumes.models import Resume


def get_by_user(db: Session, user_id: uuid.UUID) -> Resume | None:
    return db.scalar(select(Resume).where(Resume.user_id == user_id))


def storage_keys_for_users(db: Session, user_ids: list[uuid.UUID]) -> list[str]:
    if not user_ids:
        return []
    return list(db.scalars(select(Resume.storage_key).where(Resume.user_id.in_(user_ids))))


def all_storage_keys(db: Session) -> set[str]:
    return set(db.scalars(select(Resume.storage_key)))
