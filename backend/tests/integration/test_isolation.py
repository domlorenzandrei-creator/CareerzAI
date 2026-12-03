"""Cross-user access attempts and structural guarantees for data isolation.

Identity must come ONLY from a verified token. These tests try to act as another user by
supplying their id through every other channel, or by forging tokens.
"""

import base64
import json
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.main import app
from app.modules.users.models import User
from tests.conftest import register_and_login

ME = "/api/v1/me"

# Endpoints that are intentionally reachable without a token.
PUBLIC_ENDPOINTS = {
    ("GET", "/api/v1/health"),
    ("GET", "/api/v1/health/db"),
    ("POST", "/api/v1/auth/register"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/guest"),
    ("GET", "/api/v1/skills"),  # shared reference vocabulary, contains no user data
    ("GET", "/api/v1/jobs"),  # public catalogue (active listings), contains no user data
    ("GET", "/api/v1/jobs/{job_id}"),
    ("GET", "/api/v1/career-roles"),  # curated career reference data, contains no user data
    ("GET", "/api/v1/career-roles/{slug}"),
}


@pytest.fixture
def alice_and_bob(client: TestClient, db_session: Session) -> tuple[dict, User, dict, User]:
    alice_headers = register_and_login(client, "alice@example.com")
    bob_headers = register_and_login(client, "bob@example.com")
    alice = db_session.scalar(select(User).where(User.email == "alice@example.com"))
    bob = db_session.scalar(select(User).where(User.email == "bob@example.com"))
    return alice_headers, alice, bob_headers, bob


def test_each_token_sees_only_its_own_user(client: TestClient, alice_and_bob) -> None:
    alice_headers, alice, bob_headers, bob = alice_and_bob
    assert client.get(ME, headers=alice_headers).json()["id"] == str(alice.id)
    assert client.get(ME, headers=bob_headers).json()["id"] == str(bob.id)


def test_user_id_supplied_in_request_is_ignored(client: TestClient, alice_and_bob) -> None:
    alice_headers, alice, _, bob = alice_and_bob
    attempts = [
        client.get(ME, params={"user_id": str(bob.id), "id": str(bob.id)}, headers=alice_headers),
        client.get(ME, headers=alice_headers | {"X-User-Id": str(bob.id)}),
        client.request("GET", ME, json={"user_id": str(bob.id)}, headers=alice_headers),
    ]
    for r in attempts:
        assert r.status_code == 200
        assert r.json()["id"] == str(alice.id)


def test_token_forged_for_another_user_is_rejected(client: TestClient, alice_and_bob) -> None:
    alice_headers, _, _, bob = alice_and_bob
    now = datetime.now(UTC)
    claims = {
        "sub": str(bob.id),
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "iss": get_settings().jwt_issuer,
        "type": "access",
    }
    forged = [
        jwt.encode(claims, "guessed-secret-" * 3, algorithm="HS256"),  # wrong key
        jwt.encode(claims, key=None, algorithm="none"),  # unsigned
    ]
    # Alice's genuine signature with Bob's id swapped into the payload:
    header, _, signature = alice_headers["Authorization"].removeprefix("Bearer ").split(".")
    as_json = json.dumps(claims, default=lambda d: int(d.timestamp()))
    swapped = base64.urlsafe_b64encode(as_json.encode()).rstrip(b"=")
    forged.append(f"{header}.{swapped.decode()}.{signature}")

    for token in forged:
        r = client.get(ME, headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401, token
        assert str(bob.id) not in r.text


def test_guest_cannot_see_registered_user(client: TestClient, alice_and_bob) -> None:
    _, alice, _, _ = alice_and_bob
    guest = client.post("/api/v1/auth/guest").json()
    r = client.get(
        ME,
        params={"user_id": str(alice.id)},
        headers={"Authorization": f"Bearer {guest['access_token']}"},
    )
    assert r.json()["id"] == guest["user"]["id"] != str(alice.id)


# --- structural guards: fail as soon as someone adds an unsafe route ------------------------


# The OpenAPI schema is the public, version-stable list of every API operation.
OPENAPI = app.openapi()
FORBIDDEN_FIELDS = {"user_id", "owner_id"}


def _operations() -> list[tuple[str, str, dict]]:
    return [
        (method.upper(), path, op)
        for path, item in OPENAPI["paths"].items()
        for method, op in item.items()
    ]


def _body_fields(op: dict) -> set[str]:
    ref = (
        op.get("requestBody", {})
        .get("content", {})
        .get("application/json", {})
        .get("schema", {})
        .get("$ref")
    )
    if not ref:
        return set()
    return set(OPENAPI["components"]["schemas"][ref.rsplit("/", 1)[-1]].get("properties", {}))


def test_operations_are_discovered() -> None:
    """Guard against the checks below passing vacuously."""
    found = {(m, p) for m, p, _ in _operations()}
    assert found >= PUBLIC_ENDPOINTS | {("GET", ME)}


def test_no_operation_accepts_a_user_id() -> None:
    for method, path, op in _operations():
        params = {p["name"] for p in op.get("parameters", [])}
        assert not params & FORBIDDEN_FIELDS, f"{method} {path} accepts a user id parameter"
        assert not _body_fields(op) & FORBIDDEN_FIELDS, f"{method} {path} accepts a user id in body"


def test_every_non_public_operation_requires_authentication(client: TestClient) -> None:
    protected = [(m, p, op) for m, p, op in _operations() if (m, p) not in PUBLIC_ENDPOINTS]
    assert protected, "expected at least one protected route"
    for method, path, op in protected:
        assert op.get("security"), f"{method} {path} has no security requirement in OpenAPI"
        concrete = path.replace("{", "").replace("}", "")  # placeholder values for path params
        r = client.request(method, concrete)
        assert r.status_code == 401, f"{method} {path} is reachable without a token"


def test_every_admin_operation_rejects_non_admins(client: TestClient) -> None:
    admin_ops = [(m, p) for m, p, _ in _operations() if p.startswith("/api/v1/admin/")]
    assert admin_ops, "expected admin routes"
    member = register_and_login(client, "member@example.com")
    guest = {"Authorization": f"Bearer {client.post('/api/v1/auth/guest').json()['access_token']}"}
    for headers in (member, guest):
        for method, path in admin_ops:
            concrete = path.replace("{job_id}", "00000000-0000-0000-0000-000000000000")
            r = client.request(method, concrete, headers=headers, json={})
            assert r.status_code == 403, f"{method} {path} -> {r.status_code}"
            assert r.json()["code"] == "admin_required"
