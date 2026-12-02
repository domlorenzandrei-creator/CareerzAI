"""M10 hardening: rate limits, guest conversion, security headers, JSON 500s."""

import logging
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rate_limit import SlidingWindowLimiter
from app.main import create_app
from app.modules.users.models import User
from app.modules.users.service import purge_expired_guests
from tests.conftest import DEFAULT_PASSWORD, register_and_login

AUTH = "/api/v1/auth"


def guest_headers(client: TestClient) -> dict[str, str]:
    return {"Authorization": f"Bearer {client.post(f'{AUTH}/guest').json()['access_token']}"}


# --- rate limiting ---------------------------------------------------------------------------


def test_sliding_window_limiter() -> None:
    now = [0.0]
    limiter = SlidingWindowLimiter(limit=2, window_seconds=60, clock=lambda: now[0])
    assert limiter.hit("a") is None and limiter.hit("a") is None
    assert limiter.hit("a") == pytest.approx(60)
    assert limiter.hit("b") is None  # separate key
    now[0] = 30
    assert limiter.hit("a") == pytest.approx(30)
    now[0] = 60.5
    assert limiter.hit("a") is None  # oldest hit left the window


def test_login_attempts_are_rate_limited(client: TestClient, rate_limited) -> None:
    register_and_login(client, "victim@example.com")  # 1 login used
    limit = rate_limited.buckets["login"].limit
    body = {"email": "victim@example.com", "password": "wrong-password-123"}
    codes = [client.post(f"{AUTH}/login", json=body).status_code for _ in range(limit)]
    assert codes[: limit - 1] == [401] * (limit - 1)
    assert codes[-1] == 429
    r = client.post(f"{AUTH}/login", json={**body, "password": DEFAULT_PASSWORD})
    assert r.status_code == 429  # even the right password, until the window passes
    assert r.json()["code"] == "rate_limited"
    assert int(r.headers["Retry-After"]) > 0


def test_guest_creation_is_rate_limited(client: TestClient, rate_limited) -> None:
    rate_limited.buckets["guest"].limit = 3
    try:
        codes = [client.post(f"{AUTH}/guest").status_code for _ in range(4)]
    finally:
        rate_limited.buckets["guest"].limit = 30
    assert codes == [201, 201, 201, 429]


def test_rate_limits_are_off_unless_enabled(client: TestClient) -> None:
    codes = {client.post(f"{AUTH}/guest").status_code for _ in range(40)}
    assert codes == {201}


# --- guest conversion ------------------------------------------------------------------------


def test_guest_converts_in_place_and_keeps_all_data(
    client: TestClient, db_session: Session, skills
) -> None:
    headers = guest_headers(client)
    guest_id = client.get("/api/v1/me", headers=headers).json()["id"]
    client.post("/api/v1/me/profile", json={"career_stage": "student"}, headers=headers)
    client.post("/api/v1/me/profile/skills", json={"skill": "python"}, headers=headers)

    r = client.post(
        f"{AUTH}/guest/convert",
        json={"email": "  Ada@Example.com ", "password": DEFAULT_PASSWORD},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["user"] == body["user"] | {
        "id": guest_id,
        "email": "ada@example.com",
        "is_guest": False,
        "expires_at": None,
    }
    new_headers = {"Authorization": f"Bearer {body['access_token']}"}
    profile = client.get("/api/v1/me/profile", headers=new_headers).json()
    assert [s["skill"]["slug"] for s in profile["skills"]] == ["python"]

    # The new credentials work, and the guest purge never removes the account.
    login = client.post(
        f"{AUTH}/login", json={"email": "ada@example.com", "password": DEFAULT_PASSWORD}
    )
    assert login.status_code == 200
    assert purge_expired_guests(db_session, now=datetime.now(UTC) + timedelta(days=30)) == 0
    survivor = db_session.scalar(select(User).where(User.email == "ada@example.com"))
    assert survivor is not None and str(survivor.id) == guest_id and survivor.expires_at is None


def test_conversion_rejects_taken_email_and_changes_nothing(
    client: TestClient, db_session: Session
) -> None:
    register_and_login(client, "taken@example.com")
    headers = guest_headers(client)
    r = client.post(
        f"{AUTH}/guest/convert",
        json={"email": "TAKEN@example.com", "password": DEFAULT_PASSWORD},
        headers=headers,
    )
    assert r.status_code == 409 and r.json()["code"] == "email_taken"
    me = client.get("/api/v1/me", headers=headers).json()
    assert me["is_guest"] is True and me["email"] is None


def test_only_guests_can_convert(client: TestClient) -> None:
    headers = register_and_login(client, "member@example.com")
    r = client.post(
        f"{AUTH}/guest/convert",
        json={"email": "other@example.com", "password": DEFAULT_PASSWORD},
        headers=headers,
    )
    assert r.status_code == 409 and r.json()["code"] == "not_a_guest"
    assert client.post(f"{AUTH}/guest/convert", json={}).status_code == 401


@pytest.mark.parametrize(
    "body",
    [
        {"email": "not-an-email", "password": DEFAULT_PASSWORD},
        {"email": "ok@example.com", "password": "short"},
        {"email": "ok@example.com"},
    ],
)
def test_conversion_validates_input(client: TestClient, body: dict) -> None:
    r = client.post(f"{AUTH}/guest/convert", json=body, headers=guest_headers(client))
    assert r.status_code == 422
    assert "short" not in r.text  # rejected passwords are never echoed


def test_conversion_logs_no_email_or_password(client: TestClient, caplog) -> None:
    headers = guest_headers(client)
    with caplog.at_level(logging.DEBUG):
        client.post(
            f"{AUTH}/guest/convert",
            json={"email": "secret-person@example.com", "password": DEFAULT_PASSWORD},
            headers=headers,
        )
    assert "secret-person" not in caplog.text and DEFAULT_PASSWORD not in caplog.text


# --- headers and errors ----------------------------------------------------------------------


def test_security_headers_on_api_responses(client: TestClient) -> None:
    r = client.get("/api/v1/jobs")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert "no-store" not in r.headers.get("cache-control", "")  # public data may be cached


def test_personal_responses_are_not_cached(client: TestClient) -> None:
    headers = register_and_login(client, "private@example.com")
    for r in (client.get("/api/v1/me", headers=headers), client.post(f"{AUTH}/guest")):
        assert r.headers["cache-control"] == "no-store"


def test_docs_stay_usable(client: TestClient) -> None:
    r = client.get("/docs")
    assert r.status_code == 200
    assert "content-security-policy" not in r.headers  # Swagger UI loads from a CDN


def test_unhandled_errors_return_json_without_internals(caplog) -> None:
    app = create_app()

    @app.get("/api/v1/boom")
    def boom() -> None:
        raise RuntimeError("database password is hunter2")

    with caplog.at_level(logging.ERROR), TestClient(app, raise_server_exceptions=False) as c:
        r = c.get("/api/v1/boom")
    assert r.status_code == 500
    assert r.json() == {"detail": "Something went wrong on our side.", "code": "internal_error"}
    assert "hunter2" not in r.text
    assert "Unhandled RuntimeError on GET /api/v1/boom" in caplog.text
