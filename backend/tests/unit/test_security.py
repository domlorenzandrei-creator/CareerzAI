"""Password hashing and JWT verification (no database)."""

import base64
import json
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from argon2 import PasswordHasher
from pydantic import ValidationError

from app.core import security
from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.modules.auth.dependencies import get_current_registered_user
from app.modules.auth.schemas import LoginRequest, RegisterRequest
from app.modules.users.models import User

SECRET = get_settings().jwt_secret_key.get_secret_value()
ISSUER = get_settings().jwt_issuer


def _claims(**overrides) -> dict:
    now = datetime.now(UTC)
    claims = {
        "sub": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "iss": ISSUER,
        "type": "access",
    }
    claims.update(overrides)
    return {k: v for k, v in claims.items() if v is not None}


def _assert_rejected(token: str, code: str = "invalid_token") -> None:
    with pytest.raises(AuthenticationError) as exc_info:
        security.decode_access_token(token)
    assert exc_info.value.code == code
    assert exc_info.value.status_code == 401


# --- passwords -------------------------------------------------------------------------------


def test_password_hash_is_argon2id_salted_and_verifiable() -> None:
    h1, h2 = security.hash_password("correct horse"), security.hash_password("correct horse")
    assert h1.startswith("$argon2id$")
    assert h1 != h2  # random salt per hash
    assert "correct horse" not in h1
    assert security.verify_password("correct horse", h1)
    assert not security.verify_password("wrong horse", h1)


def test_verify_password_handles_garbage_hash() -> None:
    assert security.verify_password("x", "not-a-hash") is False


def test_weak_hash_parameters_need_rehash() -> None:
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash("pw")
    assert security.password_needs_rehash(weak)
    assert not security.password_needs_rehash(security.hash_password("pw"))


# --- tokens ----------------------------------------------------------------------------------


def test_token_round_trip() -> None:
    user_id = uuid.uuid4()
    token, expires_at = security.create_access_token(user_id)
    assert security.decode_access_token(token) == user_id
    expected = timedelta(minutes=get_settings().access_token_expire_minutes)
    assert abs((expires_at - datetime.now(UTC)) - expected) < timedelta(seconds=5)


def test_expired_token_rejected() -> None:
    past = datetime.now(UTC) - timedelta(hours=2)
    token, _ = security.create_access_token(
        uuid.uuid4(), now=past, expires_at=past + timedelta(minutes=1)
    )
    _assert_rejected(token, "token_expired")


def test_token_signed_with_other_key_rejected() -> None:
    _assert_rejected(jwt.encode(_claims(), "attacker-key-" * 4, algorithm="HS256"))


def test_unsigned_alg_none_token_rejected() -> None:
    _assert_rejected(jwt.encode(_claims(), key=None, algorithm="none"))


def test_tampered_payload_rejected() -> None:
    token, _ = security.create_access_token(uuid.uuid4())
    header, _payload, signature = token.split(".")
    as_json = json.dumps(_claims(), default=lambda d: int(d.timestamp()))
    forged = base64.urlsafe_b64encode(as_json.encode()).rstrip(b"=").decode()
    _assert_rejected(f"{header}.{forged}.{signature}")


@pytest.mark.parametrize(
    "overrides",
    [
        {"type": "refresh"},
        {"iss": "someone-else"},
        {"sub": "not-a-uuid"},
        {"type": None},  # missing claim
        {"exp": None},
        {"sub": None},
    ],
    ids=["wrong-type", "wrong-issuer", "bad-sub", "no-type", "no-exp", "no-sub"],
)
def test_invalid_claims_rejected(overrides: dict) -> None:
    _assert_rejected(jwt.encode(_claims(**overrides), SECRET, algorithm="HS256"))


@pytest.mark.parametrize("token", ["", "abc", "a.b.c"])
def test_malformed_token_rejected(token: str) -> None:
    _assert_rejected(token)


# --- request schemas -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "not-an-email", "password": "longenough"},
        {"email": "a@example.com", "password": "short"},
        {"email": "a@example.com", "password": " " * 10},
        {"email": "a@example.com", "password": "x" * 129},
        {"email": "a@example.com"},
    ],
    ids=["bad-email", "short-pw", "blank-pw", "long-pw", "missing-pw"],
)
def test_register_request_validation(payload: dict) -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(**payload)


def test_passwords_are_masked_in_repr() -> None:
    assert "s3cret-pass" not in repr(RegisterRequest(email="a@example.com", password="s3cret-pass"))
    assert "s3cret-pass" not in repr(LoginRequest(email="a@example.com", password="s3cret-pass"))


# --- dependencies ----------------------------------------------------------------------------


def test_registered_only_dependency_rejects_guests() -> None:
    guest = User(is_guest=True, expires_at=datetime.now(UTC) + timedelta(hours=1))
    with pytest.raises(PermissionDeniedError):
        get_current_registered_user(guest)
    member = User(email="m@example.com", hashed_password="h", is_guest=False)
    assert get_current_registered_user(member) is member
