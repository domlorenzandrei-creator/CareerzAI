"""Authentication logic: registration, login, guest sessions, token → user resolution."""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core import security
from app.core.exceptions import AuthenticationError
from app.modules.auth.schemas import GuestSessionResponse, TokenResponse
from app.modules.users import service as users_service
from app.modules.users.models import User
from app.modules.users.schemas import UserRead

# Logs carry user ids only: never emails, passwords, hashes or tokens.
logger = logging.getLogger(__name__)

INVALID_CREDENTIALS = "Incorrect email or password"


def register(db: Session, *, email: str, password: str) -> User:
    user = users_service.create_registered_user(
        db, email=email, password_hash=security.hash_password(password)
    )
    logger.info("User registered: id=%s", user.id)
    return user


def login(db: Session, *, email: str, password: str) -> TokenResponse:
    """Same error (and similar timing) for unknown email, wrong password, or disabled account."""
    user = users_service.get_user_by_email(db, email)
    if user is None or user.hashed_password is None:
        security.verify_dummy_password(password)
        logger.info("Failed login: unknown account")
        raise AuthenticationError(INVALID_CREDENTIALS, code="invalid_credentials")
    if not security.verify_password(password, user.hashed_password) or not user.is_active:
        logger.info("Failed login: id=%s", user.id)
        raise AuthenticationError(INVALID_CREDENTIALS, code="invalid_credentials")

    if security.password_needs_rehash(user.hashed_password):
        users_service.update_password_hash(db, user, security.hash_password(password))

    token, expires_at = security.create_access_token(user.id)
    logger.info("User logged in: id=%s", user.id)
    return TokenResponse(access_token=token, expires_at=expires_at)


def start_guest_session(db: Session) -> GuestSessionResponse:
    """Create a temporary guest user. The token lives exactly as long as the guest account
    (guests have no password, so they couldn't log in again after a shorter token expired)."""
    user = users_service.create_guest_user(db)  # DB CHECK guarantees expires_at is set
    token, expires_at = security.create_access_token(user.id, expires_at=user.expires_at)
    logger.info("Guest session started: id=%s", user.id)
    return GuestSessionResponse(
        access_token=token, expires_at=expires_at, user=UserRead.model_validate(user)
    )


def convert_guest(db: Session, user: User, *, email: str, password: str) -> GuestSessionResponse:
    """Register the calling guest with an email and password, keeping all their data."""
    users_service.convert_guest(
        db, user, email=email, password_hash=security.hash_password(password)
    )
    token, expires_at = security.create_access_token(user.id)
    logger.info("Guest converted to registered account: id=%s", user.id)
    return GuestSessionResponse(
        access_token=token, expires_at=expires_at, user=UserRead.model_validate(user)
    )


def get_user_from_token(db: Session, token: str) -> User:
    """Verify the token, then re-check the user in the DB on every request.

    The DB check means deleted/disabled users and expired guests lose access immediately,
    even if their token's own `exp` hasn't passed yet.
    """
    user_id: uuid.UUID = security.decode_access_token(token)
    user = users_service.get_user(db, user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("Invalid token", code="invalid_token")
    if users_service.is_guest_expired(user, datetime.now(UTC)):
        raise AuthenticationError("Guest session has expired", code="guest_expired")
    return user
