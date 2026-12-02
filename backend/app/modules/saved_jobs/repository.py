"""Database access for saved jobs. Every function is scoped by the owner's user_id."""

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.modules.saved_jobs.models import SavedJob


def list_page(db: Session, user_id: uuid.UUID, limit: int, offset: int) -> list[SavedJob]:
    stmt = (
        select(SavedJob)
        .where(SavedJob.user_id == user_id)
        .order_by(SavedJob.created_at.desc(), SavedJob.id)
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))


def count(db: Session, user_id: uuid.UUID) -> int:
    stmt = select(func.count()).select_from(SavedJob).where(SavedJob.user_id == user_id)
    return db.scalar(stmt) or 0


def get(db: Session, user_id: uuid.UUID, job_id: uuid.UUID) -> SavedJob | None:
    return db.scalar(select(SavedJob).where(SavedJob.user_id == user_id, SavedJob.job_id == job_id))


def saved_ids(db: Session, user_id: uuid.UUID, job_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    if not job_ids:
        return set()
    stmt = select(SavedJob.job_id).where(SavedJob.user_id == user_id, SavedJob.job_id.in_(job_ids))
    return set(db.scalars(stmt))


def remove(db: Session, user_id: uuid.UUID, job_id: uuid.UUID) -> int:
    result = db.execute(
        delete(SavedJob).where(SavedJob.user_id == user_id, SavedJob.job_id == job_id)
    )
    return result.rowcount  # type: ignore[attr-defined]
