"""Cross-user access attempts against profiles and profile skills.

Alice owns a profile and a skill entry. Bob (registered) and a guest try to read or modify
them through every channel the API offers. All attempts must fail without changing Alice's
data, and the errors must not reveal that her data exists.
"""

import uuid

import pytest
from fastapi.testclient import TestClient

from tests.conftest import register_and_login

PROFILE = "/api/v1/me/profile"
SKILLS = f"{PROFILE}/skills"


@pytest.fixture
def alice(client: TestClient, skills) -> dict:
    headers = register_and_login(client, "alice@example.com")
    client.post(
        PROFILE,
        json={"career_stage": "experienced", "location": "Alice City", "years_experience": 8},
        headers=headers,
    )
    entry = client.post(SKILLS, json={"skill": "python", "proficiency": 5}, headers=headers).json()
    me = client.get("/api/v1/me", headers=headers).json()
    return {"headers": headers, "entry_id": entry["id"], "user_id": me["id"]}


@pytest.fixture(params=["registered", "guest"])
def attacker(request, client: TestClient) -> dict[str, str]:
    if request.param == "registered":
        return register_and_login(client, "bob@example.com")
    token = client.post("/api/v1/auth/guest").json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def alice_state(client: TestClient, alice: dict) -> dict:
    return client.get(PROFILE, headers=alice["headers"]).json()


def test_cannot_read_another_users_profile(client: TestClient, alice, attacker) -> None:
    r = client.get(PROFILE, headers=attacker, params={"user_id": alice["user_id"]})
    assert r.status_code == 404
    assert "Alice City" not in r.text
    r = client.get(SKILLS, headers=attacker, params={"user_id": alice["user_id"]})
    assert r.status_code == 404


def test_cannot_update_another_users_skill_entry(client: TestClient, alice, attacker) -> None:
    before = alice_state(client, alice)
    r = client.patch(f"{SKILLS}/{alice['entry_id']}", json={"proficiency": 1}, headers=attacker)
    assert r.status_code == 404
    assert alice_state(client, alice) == before


def test_cannot_delete_another_users_skill_entry(client: TestClient, alice, attacker) -> None:
    r = client.delete(f"{SKILLS}/{alice['entry_id']}", headers=attacker)
    assert r.status_code == 404
    assert len(alice_state(client, alice)["skills"]) == 1


def test_foreign_and_nonexistent_ids_are_indistinguishable(
    client: TestClient, alice, attacker
) -> None:
    """Same status and body for 'belongs to someone else' and 'does not exist'."""
    client.post(PROFILE, json={"career_stage": "student"}, headers=attacker)
    foreign = client.delete(f"{SKILLS}/{alice['entry_id']}", headers=attacker)
    missing = client.delete(f"{SKILLS}/{uuid.uuid4()}", headers=attacker)
    assert (foreign.status_code, foreign.json()) == (missing.status_code, missing.json())


def test_attackers_own_writes_never_touch_alices_data(client: TestClient, alice, attacker) -> None:
    before = alice_state(client, alice)
    client.post(
        PROFILE, json={"career_stage": "student", "location": "Elsewhere"}, headers=attacker
    )
    client.patch(PROFILE, json={"location": "Hacked"}, headers=attacker)
    entry = client.post(SKILLS, json={"skill": "python", "proficiency": 1}, headers=attacker).json()
    client.patch(f"{SKILLS}/{entry['id']}", json={"proficiency": 2}, headers=attacker)
    client.delete(f"{SKILLS}/{entry['id']}", headers=attacker)

    assert alice_state(client, alice) == before
    own = client.get(PROFILE, headers=attacker).json()
    assert own["location"] == "Hacked"
    assert own["id"] != before["id"]


@pytest.mark.parametrize("field", ["user_id", "owner_id", "profile_id", "id"])
def test_owner_fields_in_bodies_are_rejected(client: TestClient, alice, attacker, field) -> None:
    """Supplying an owner/profile id is a 422, never a way to target someone else's data."""
    target = alice["user_id"] if field in ("user_id", "owner_id") else str(uuid.uuid4())
    attempts = [
        client.post(PROFILE, json={"career_stage": "student", field: target}, headers=attacker),
        client.patch(PROFILE, json={"location": "x", field: target}, headers=attacker),
        client.post(SKILLS, json={"skill": "python", field: target}, headers=attacker),
        client.patch(
            f"{SKILLS}/{alice['entry_id']}",
            json={"proficiency": 1, field: target},
            headers=attacker,
        ),
    ]
    for r in attempts:
        assert r.status_code == 422, r.text
        assert r.json()["code"] == "validation_error"
    assert alice_state(client, alice)["location"] == "Alice City"


def test_anonymous_requests_are_rejected(client: TestClient, alice) -> None:
    for method, url in [
        ("GET", PROFILE),
        ("PATCH", PROFILE),
        ("GET", SKILLS),
        ("DELETE", f"{SKILLS}/{alice['entry_id']}"),
    ]:
        assert client.request(method, url, json={}).status_code == 401
