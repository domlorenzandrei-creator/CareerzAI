"""Registration, login, token handling, and guest sessions through the real API + DB."""

import logging
import uuid
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import get_settings
from app.modules.profiles.models import CandidateProfile
from app.modules.users.models import User
from app.modules.users.service import purge_expired_guests
from app.shared.enums import CareerStage
from tests.conftest import DEFAULT_PASSWORD, register_and_login

REGISTER, LOGIN, GUEST, ME = (
    "/api/v1/auth/register",
    "/api/v1/auth/login",
    "/api/v1/auth/guest",
    "/api/v1/me",
)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def get_user(db: Session, email: str) -> User:
    return db.scalar(select(User).where(User.email == email))


# --- registration ----------------------------------------------------------------------------


def test_register_returns_public_fields_only(client: TestClient, db_session: Session) -> None:
    r = client.post(REGISTER, json={"email": "  Ada@Example.COM ", "password": DEFAULT_PASSWORD})
    assert r.status_code == 201
    body = r.json()
    assert set(body) == {"id", "email", "is_guest", "expires_at", "created_at"}
    assert body["email"] == "ada@example.com"  # normalised
    assert body["is_guest"] is False
    assert DEFAULT_PASSWORD not in r.text

    stored = get_user(db_session, "ada@example.com")
    assert stored.hashed_password.startswith("$argon2id$")
    assert stored.hashed_password not in r.text


def test_register_duplicate_email_is_case_insensitive(client: TestClient) -> None:
    client.post(REGISTER, json={"email": "dup@example.com", "password": DEFAULT_PASSWORD})
    r = client.post(REGISTER, json={"email": "DUP@example.com", "password": DEFAULT_PASSWORD})
    assert r.status_code == 409
    assert r.json() == {"detail": "Email is already registered", "code": "email_taken"}


def test_register_ignores_privileged_fields(client: TestClient, db_session: Session) -> None:
    """Mass-assignment: clients can't make themselves guests/inactive or pick their id."""
    forced_id = str(uuid.uuid4())
    r = client.post(
        REGISTER,
        json={
            "email": "mass@example.com",
            "password": DEFAULT_PASSWORD,
            "id": forced_id,
            "is_guest": True,
            "is_active": False,
            "hashed_password": "x",
        },
    )
    assert r.status_code == 201
    assert r.json()["id"] != forced_id
    user = get_user(db_session, "mass@example.com")
    assert user.is_active and not user.is_guest
    assert security.verify_password(DEFAULT_PASSWORD, user.hashed_password)


def test_validation_errors_do_not_echo_the_password(client: TestClient) -> None:
    r = client.post(REGISTER, json={"email": "v@example.com", "password": "short7!"})
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"
    assert r.json()["detail"][0]["loc"] == ["body", "password"]
    assert "short7!" not in r.text

    r = client.post(REGISTER, json={"email": "not-an-email", "password": DEFAULT_PASSWORD})
    assert r.status_code == 422
    assert DEFAULT_PASSWORD not in r.text


# --- login -----------------------------------------------------------------------------------


def test_login_and_me(client: TestClient) -> None:
    headers = register_and_login(client, "me@example.com")
    r = client.get(ME, headers=headers)
    assert r.status_code == 200
    assert r.json()["email"] == "me@example.com"
    assert "hashed_password" not in r.text


def test_login_response_shape(client: TestClient) -> None:
    client.post(REGISTER, json={"email": "shape@example.com", "password": DEFAULT_PASSWORD})
    r = client.post(LOGIN, json={"email": "SHAPE@example.com", "password": DEFAULT_PASSWORD})
    assert r.status_code == 200  # email lookup is case-insensitive
    body = r.json()
    assert set(body) == {"access_token", "token_type", "expires_at"}
    assert body["token_type"] == "bearer"


def test_wrong_password_and_unknown_email_look_identical(client: TestClient) -> None:
    client.post(REGISTER, json={"email": "known@example.com", "password": DEFAULT_PASSWORD})
    wrong_pw = client.post(LOGIN, json={"email": "known@example.com", "password": "nope-nope"})
    unknown = client.post(LOGIN, json={"email": "ghost@example.com", "password": "nope-nope"})
    for r in (wrong_pw, unknown):
        assert r.status_code == 401
        assert r.headers["WWW-Authenticate"] == "Bearer"
    assert (
        wrong_pw.json()
        == unknown.json()
        == {
            "detail": "Incorrect email or password",
            "code": "invalid_credentials",
        }
    )


def test_inactive_user_cannot_log_in(client: TestClient, db_session: Session) -> None:
    client.post(REGISTER, json={"email": "off@example.com", "password": DEFAULT_PASSWORD})
    get_user(db_session, "off@example.com").is_active = False
    db_session.commit()
    r = client.post(LOGIN, json={"email": "off@example.com", "password": DEFAULT_PASSWORD})
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_credentials"


def test_login_upgrades_outdated_password_hash(client: TestClient, db_session: Session) -> None:
    client.post(REGISTER, json={"email": "old@example.com", "password": DEFAULT_PASSWORD})
    user = get_user(db_session, "old@example.com")
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(DEFAULT_PASSWORD)
    user.hashed_password = weak
    db_session.commit()

    r = client.post(LOGIN, json={"email": "old@example.com", "password": DEFAULT_PASSWORD})
    assert r.status_code == 200
    db_session.refresh(user)
    assert user.hashed_password != weak
    assert not security.password_needs_rehash(user.hashed_password)


# --- protected endpoint / token failures -----------------------------------------------------


def test_me_requires_a_token(client: TestClient) -> None:
    r = client.get(ME)
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"] == "Bearer"
    assert r.json() == {"detail": "Not authenticated", "code": "not_authenticated"}


def test_me_rejects_non_bearer_scheme(client: TestClient) -> None:
    r = client.get(ME, headers={"Authorization": "Basic dXNlcjpwYXNz"})
    assert r.status_code == 401


def test_me_rejects_garbage_token(client: TestClient) -> None:
    r = client.get(ME, headers=bearer("not.a.jwt"))
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_token"


def test_me_rejects_expired_token(client: TestClient, db_session: Session) -> None:
    register_and_login(client, "exp@example.com")
    user = get_user(db_session, "exp@example.com")
    past = datetime.now(UTC) - timedelta(hours=3)
    token, _ = security.create_access_token(user.id, now=past, expires_at=past + timedelta(hours=1))
    r = client.get(ME, headers=bearer(token))
    assert r.status_code == 401
    assert r.json()["code"] == "token_expired"


def test_token_stops_working_when_user_is_deleted(client: TestClient, db_session: Session) -> None:
    headers = register_and_login(client, "gone@example.com")
    db_session.delete(get_user(db_session, "gone@example.com"))
    db_session.commit()
    r = client.get(ME, headers=headers)
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_token"


def test_token_stops_working_when_user_is_deactivated(
    client: TestClient, db_session: Session
) -> None:
    headers = register_and_login(client, "ban@example.com")
    get_user(db_session, "ban@example.com").is_active = False
    db_session.commit()
    assert client.get(ME, headers=headers).status_code == 401


def test_token_for_nonexistent_user_rejected(client: TestClient) -> None:
    token, _ = security.create_access_token(uuid.uuid4())
    assert client.get(ME, headers=bearer(token)).status_code == 401


# --- guests ----------------------------------------------------------------------------------


def test_guest_session(client: TestClient) -> None:
    r = client.post(GUEST)
    assert r.status_code == 201
    body = r.json()
    user = body["user"]
    assert user["is_guest"] is True
    assert user["email"] is None
    assert body["expires_at"] == user["expires_at"]  # token lives exactly as long as the guest
    expires = datetime.fromisoformat(user["expires_at"])
    expected = datetime.now(UTC) + timedelta(hours=get_settings().guest_session_hours)
    assert abs(expires - expected) < timedelta(minutes=1)

    me = client.get(ME, headers=bearer(body["access_token"]))
    assert me.status_code == 200
    assert me.json()["id"] == user["id"]


def test_each_guest_session_is_a_separate_user(client: TestClient) -> None:
    a, b = client.post(GUEST).json(), client.post(GUEST).json()
    assert a["user"]["id"] != b["user"]["id"]


def test_expired_guest_is_rejected_even_with_unexpired_token(
    client: TestClient, db_session: Session
) -> None:
    body = client.post(GUEST).json()
    guest = db_session.get(User, uuid.UUID(body["user"]["id"]))
    guest.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.commit()

    r = client.get(ME, headers=bearer(body["access_token"]))
    assert r.status_code == 401
    assert r.json() == {"detail": "Guest session has expired", "code": "guest_expired"}


def test_purge_expired_guests_removes_only_expired_guests_and_their_data(
    client: TestClient, db_session: Session
) -> None:
    expired_id = uuid.UUID(client.post(GUEST).json()["user"]["id"])
    active_id = uuid.UUID(client.post(GUEST).json()["user"]["id"])
    register_and_login(client, "keep@example.com")

    expired = db_session.get(User, expired_id)
    expired.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    expired.profile = CandidateProfile(career_stage=CareerStage.STUDENT)
    db_session.commit()

    assert purge_expired_guests(db_session) == 1
    db_session.expire_all()
    assert db_session.get(User, expired_id) is None
    assert db_session.get(User, active_id) is not None
    assert get_user(db_session, "keep@example.com") is not None
    assert db_session.scalar(select(func.count()).select_from(CandidateProfile)) == 0


# --- logging hygiene -------------------------------------------------------------------------


def test_logs_never_contain_secrets_or_emails(client: TestClient, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    email, password = "logcheck@example.com", "very-secret-password-123"
    client.post(REGISTER, json={"email": email, "password": password})
    token = client.post(LOGIN, json={"email": email, "password": password}).json()["access_token"]
    client.post(LOGIN, json={"email": email, "password": "wrong-password"})
    client.post(LOGIN, json={"email": "nobody@example.com", "password": password})
    client.get(ME, headers=bearer(token))

    assert caplog.records, "expected auth events to be logged"
    logged = "\n".join(r.getMessage() for r in caplog.records)
    for secret in (password, "wrong-password", email, token, "$argon2"):
        assert secret not in logged
