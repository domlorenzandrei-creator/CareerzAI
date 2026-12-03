"""User business logic. Other modules (e.g. auth) use this, never the users repository."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError
from app.modules.resumes import service as resumes_service
from app.modules.users import repository
from app.modules.users.models import User


def normalize_email(email: str) -> str:
    """Emails are case-insensitive in practice, so store and look them up lower-cased."""
    return email.strip().lower()


def get_user(db: Session, user_id: uuid.UUID) -> User | None:
    return repository.get_by_id(db, user_id)


def get_user_by_email(db: Session, email: str) -> User | None:
    return repository.get_by_email(db, normalize_email(email))


def create_registered_user(db: Session, *, email: str, password_hash: str) -> User:
    email = normalize_email(email)
    if repository.get_by_email(db, email) is not None:
        raise ConflictError("Email is already registered", code="email_taken")
    try:
        user = repository.add(db, User(email=email, hashed_password=password_hash))
        db.commit()
    except IntegrityError as exc:  # lost a race with a concurrent registration
        db.rollback()
        raise ConflictError("Email is already registered", code="email_taken") from exc
    return user


def create_guest_user(db: Session, *, now: datetime | None = None) -> User:
    now = now or datetime.now(UTC)
    expires_at = now + timedelta(hours=get_settings().guest_session_hours)
    user = repository.add(db, User(is_guest=True, expires_at=expires_at))
    db.commit()
    return user


def convert_guest(db: Session, user: User, *, email: str, password_hash: str) -> User:
    """Turn the caller's guest account into a registered one IN PLACE.

    Same user id, so the profile, skills, resume, saved jobs and feedback are kept as they are.
    The expiry is removed, so the guest purge no longer applies.
    """
    if not user.is_guest:
        raise ConflictError("This account is already registered", code="not_a_guest")
    email = normalize_email(email)
    if repository.get_by_email(db, email) is not None:
        raise ConflictError("Email is already registered", code="email_taken")
    # All four columns change together to satisfy the guest-xor-registered CHECK constraint.
    user.email = email
    user.hashed_password = password_hash
    user.is_guest = False
    user.expires_at = None
    try:
        db.commit()
    except IntegrityError as exc:  # concurrent registration took the email
        db.rollback()
        raise ConflictError("Email is already registered", code="email_taken") from exc
    return user


def set_admin(db: Session, email: str, is_admin: bool) -> User:
    """Grant/revoke catalogue admin rights. Operator-only (CLI); no API endpoint calls this."""
    user = repository.get_by_email(db, normalize_email(email))
    if user is None:
        raise NotFoundError("No registered user with that email", code="user_not_found")
    user.is_admin = is_admin
    db.commit()
    return user


def update_password_hash(db: Session, user: User, password_hash: str) -> None:
    user.hashed_password = password_hash
    db.commit()


def is_guest_expired(user: User, now: datetime | None = None) -> bool:
    return (
        user.is_guest
        and user.expires_at is not None
        and user.expires_at <= (now or datetime.now(UTC))
    )


def _delete_users(db: Session, user_ids: list[uuid.UUID]) -> int:
    """Delete users and everything they own: DB rows via CASCADE, then their stored files.

    File keys are collected first (the rows are gone after the delete), and the files are
    removed only after the commit succeeds. If removal fails, the orphan sweeper cleans up.
    """
    file_keys = resumes_service.storage_keys_for_users(db, user_ids)
    count = repository.delete_by_ids(db, user_ids)
    db.commit()
    resumes_service.remove_files(file_keys)
    return count


def delete_account(db: Session, user_id: uuid.UUID) -> None:
    """Permanently delete the caller's account and all their data (profile, resume, …)."""
    _delete_users(db, [user_id])


def purge_expired_guests(db: Session, *, now: datetime | None = None) -> int:
    return _delete_users(db, repository.expired_guest_ids(db, now or datetime.now(UTC)))
