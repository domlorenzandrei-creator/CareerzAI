"""Password hashing (Argon2) and JWT access tokens.

Passwords: Argon2id with argon2-cffi's defaults (RFC 9106 "low memory" profile). The hash string
embeds its own salt and parameters, so `needs_rehash` can upgrade old hashes on login.

Tokens: short-lived, HS256-signed JWTs. Claims: `sub` (user id), `iat`, `exp`, `iss`, `type`.
Decoding pins the algorithm list, so a token claiming `alg: none` or another algorithm is rejected.
"""

import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError

_hasher = PasswordHasher()

ACCESS_TOKEN_TYPE = "access"


# --- passwords -----------------------------------------------------------------------------


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


@lru_cache
def _dummy_hash() -> str:
    return _hasher.hash("timing-equaliser-not-a-real-password")


def verify_dummy_password(password: str) -> None:
    """Burn the same CPU time as a real check when the email doesn't exist.

    Without this, "unknown email" answers much faster than "wrong password", which lets an
    attacker discover which emails are registered by timing the login endpoint.
    """
    verify_password(password, _dummy_hash())


# --- tokens --------------------------------------------------------------------------------


def create_access_token(
    user_id: uuid.UUID, *, expires_at: datetime | None = None, now: datetime | None = None
) -> tuple[str, datetime]:
    """Return (token, expiry). Default expiry: now + ACCESS_TOKEN_EXPIRE_MINUTES."""
    settings = get_settings()
    now = now or datetime.now(UTC)
    expires_at = expires_at or now + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": expires_at,
        "iss": settings.jwt_issuer,
        "type": ACCESS_TOKEN_TYPE,
    }
    token = jwt.encode(
        payload, settings.jwt_secret_key.get_secret_value(), algorithm=settings.jwt_algorithm
    )
    return token, expires_at


def decode_access_token(token: str) -> uuid.UUID:
    """Verify signature, expiry, issuer and type; return the user id. Raises AuthenticationError."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            options={"require": ["sub", "exp", "iat", "iss", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Token has expired", code="token_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Invalid token", code="invalid_token") from exc

    if payload.get("type") != ACCESS_TOKEN_TYPE:
        raise AuthenticationError("Invalid token", code="invalid_token")
    try:
        return uuid.UUID(payload["sub"])
    except (ValueError, TypeError) as exc:
        raise AuthenticationError("Invalid token", code="invalid_token") from exc
