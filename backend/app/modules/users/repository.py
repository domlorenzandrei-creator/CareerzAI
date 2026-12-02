"""Database access for users. No business rules here."""

import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.modules.users.models import User


def get_by_id(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)


def get_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email))


def add(db: Session, user: User) -> User:
    db.add(user)
    db.flush()
    return user


def expired_guest_ids(db: Session, now: datetime) -> list[uuid.UUID]:
    stmt = select(User.id).where(User.is_guest.is_(True), User.expires_at <= now)
    return list(db.scalars(stmt))


def delete_by_ids(db: Session, user_ids: list[uuid.UUID]) -> int:
    """Delete users; profiles, resumes, embeddings etc. go via ON DELETE CASCADE."""
    if not user_ids:
        return 0
    result = db.execute(delete(User).where(User.id.in_(user_ids)))
    return result.rowcount or 0
