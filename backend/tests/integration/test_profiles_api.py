"""Candidate profile and profile-skill endpoints (single user; isolation is in another file)."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.profiles import service as profiles_service
from app.modules.skills.models import Skill
from tests.conftest import register_and_login

PROFILE = "/api/v1/me/profile"
SKILLS = f"{PROFILE}/skills"

FULL_PROFILE = {
    "career_stage": "career_shifter",
    "headline": "  Teacher moving into backend development ",
    "summary": "Taught math for 6 years; now building APIs.",
    "current_title": "Math Teacher",
    "target_roles": ["Backend Engineer", "backend engineer", "Data Engineer"],
    "years_experience": 6.5,
    "education_level": "bachelor",
    "field_of_study": "Mathematics",
    "location": "Manila",
    "preferred_work_mode": "remote",
    "desired_salary_min": 60000,
    "salary_currency": "php",
}


@pytest.fixture
def auth(client: TestClient) -> dict[str, str]:
    return register_and_login(client, "owner@example.com")


@pytest.fixture
def profile(client: TestClient, auth) -> dict:
    r = client.post(PROFILE, json={"career_stage": "student"}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


def add_skill(client, auth, skill: str, **extra) -> dict:
    r = client.post(SKILLS, json={"skill": skill, **extra}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


# --- profile ---------------------------------------------------------------------------------


def test_profile_not_found_before_creation(client: TestClient, auth) -> None:
    r = client.get(PROFILE, headers=auth)
    assert r.status_code == 404
    assert r.json()["code"] == "profile_not_found"
    assert client.patch(PROFILE, json={"location": "x"}, headers=auth).status_code == 404


def test_create_minimal_profile_defaults(profile: dict) -> None:
    assert profile["career_stage"] == "student"
    assert profile["years_experience"] == 0
    assert profile["target_roles"] == []
    assert profile["skills"] == []
    assert "user_id" not in profile


def test_create_full_profile_normalises_input(client: TestClient, auth) -> None:
    r = client.post(PROFILE, json=FULL_PROFILE, headers=auth)
    assert r.status_code == 201
    body = r.json()
    assert body["headline"] == "Teacher moving into backend development"
    assert body["target_roles"] == ["Backend Engineer", "Data Engineer"]
    assert body["salary_currency"] == "PHP"
    assert body["years_experience"] == 6.5
    assert client.get(PROFILE, headers=auth).json() == body


def test_create_profile_twice_conflicts(client: TestClient, auth, profile) -> None:
    r = client.post(PROFILE, json={"career_stage": "experienced"}, headers=auth)
    assert r.status_code == 409
    assert r.json()["code"] == "profile_exists"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"career_stage": "wizard"},
        {"career_stage": "student", "years_experience": 99},
        {"career_stage": "student", "desired_salary_min": 100},
        {"career_stage": "student", "target_roles": [f"R{i}" for i in range(11)]},
        {"career_stage": "student", "user_id": str(uuid.uuid4())},
    ],
)
def test_create_profile_validation(client: TestClient, auth, payload: dict) -> None:
    r = client.post(PROFILE, json=payload, headers=auth)
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"


def test_patch_changes_only_sent_fields(client: TestClient, auth) -> None:
    client.post(PROFILE, json=FULL_PROFILE, headers=auth)
    r = client.patch(PROFILE, json={"location": "Cebu", "field_of_study": None}, headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["location"] == "Cebu"
    assert body["field_of_study"] is None
    assert body["current_title"] == "Math Teacher"  # untouched
    assert body["target_roles"] == ["Backend Engineer", "Data Engineer"]  # untouched


def test_patch_career_stage_and_experience(client: TestClient, auth, profile) -> None:
    r = client.patch(
        PROFILE,
        json={"career_stage": "fresh_graduate", "years_experience": 0.5, "target_roles": ["QA"]},
        headers=auth,
    )
    assert r.status_code == 200
    assert (r.json()["career_stage"], r.json()["years_experience"]) == ("fresh_graduate", 0.5)


def test_patch_validates_salary_against_stored_values(client: TestClient, auth) -> None:
    client.post(PROFILE, json=FULL_PROFILE, headers=auth)
    # Clearing only the currency would leave an amount without a currency:
    r = client.patch(PROFILE, json={"salary_currency": None}, headers=auth)
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_salary"
    assert client.get(PROFILE, headers=auth).json()["salary_currency"] == "PHP"  # unchanged
    # Clearing both together is fine:
    r = client.patch(
        PROFILE, json={"salary_currency": None, "desired_salary_min": None}, headers=auth
    )
    assert r.status_code == 200
    assert r.json()["desired_salary_min"] is None


@pytest.mark.parametrize(
    "payload",
    [{"career_stage": None}, {"years_experience": None}, {"id": str(uuid.uuid4())}],
)
def test_patch_validation(client: TestClient, auth, profile, payload: dict) -> None:
    assert client.patch(PROFILE, json=payload, headers=auth).status_code == 422


# --- skills ----------------------------------------------------------------------------------


def test_add_skill_by_alias_returns_canonical_skill(client: TestClient, auth, profile, skills):
    entry = add_skill(client, auth, "postgres", proficiency=4, years_used=2)
    assert entry["skill"]["slug"] == "postgresql"
    assert entry["skill"]["name"] == "PostgreSQL"
    assert (entry["proficiency"], entry["proficiency_label"]) == (4, "advanced")
    assert entry["years_used"] == 2.0


def test_add_skill_defaults_and_case_insensitive(client: TestClient, auth, profile, skills):
    entry = add_skill(client, auth, "  DOCKER ")
    assert entry["skill"]["slug"] == "docker"
    assert (entry["proficiency"], entry["proficiency_label"]) == (3, "intermediate")


def test_duplicate_skill_rejected_even_via_alias(client: TestClient, auth, profile, skills):
    add_skill(client, auth, "postgresql")
    r = client.post(SKILLS, json={"skill": "psql"}, headers=auth)
    assert r.status_code == 409
    assert r.json() == {
        "detail": "'PostgreSQL' is already in your profile",
        "code": "duplicate_skill",
    }


def test_unknown_skill(client: TestClient, auth, profile, skills) -> None:
    r = client.post(SKILLS, json={"skill": "underwater basket weaving"}, headers=auth)
    assert r.status_code == 422
    assert r.json()["code"] == "unknown_skill"


@pytest.mark.parametrize("proficiency", [0, 6, "high", None])
def test_invalid_proficiency(client: TestClient, auth, profile, skills, proficiency) -> None:
    r = client.post(SKILLS, json={"skill": "python", "proficiency": proficiency}, headers=auth)
    assert r.status_code == 422


def test_skills_require_a_profile(client: TestClient, auth, skills) -> None:
    for r in (
        client.get(SKILLS, headers=auth),
        client.post(SKILLS, json={"skill": "python"}, headers=auth),
    ):
        assert r.status_code == 404
        assert r.json()["code"] == "profile_not_found"


def test_list_skills_sorted_and_embedded_in_profile(client: TestClient, auth, profile, skills):
    for name in ("sql", "docker", "python"):
        add_skill(client, auth, name)
    listed = client.get(SKILLS, headers=auth).json()
    assert [e["skill"]["name"] for e in listed] == ["Docker", "Python", "SQL"]
    embedded = client.get(PROFILE, headers=auth).json()["skills"]
    assert {e["id"] for e in embedded} == {e["id"] for e in listed}


def test_update_skill(client: TestClient, auth, profile, skills) -> None:
    entry = add_skill(client, auth, "python", years_used=1)
    r = client.patch(f"{SKILLS}/{entry['id']}", json={"proficiency": 5}, headers=auth)
    assert r.status_code == 200
    assert (r.json()["proficiency"], r.json()["years_used"]) == (5, 1.0)

    r = client.patch(f"{SKILLS}/{entry['id']}", json={"years_used": None}, headers=auth)
    assert (r.json()["proficiency"], r.json()["years_used"]) == (5, None)


@pytest.mark.parametrize(
    "payload", [{}, {"proficiency": None}, {"proficiency": 9}, {"skill": "go"}]
)
def test_update_skill_validation(client: TestClient, auth, profile, skills, payload) -> None:
    entry = add_skill(client, auth, "python")
    assert client.patch(f"{SKILLS}/{entry['id']}", json=payload, headers=auth).status_code == 422


def test_remove_skill(client: TestClient, auth, profile, skills) -> None:
    entry = add_skill(client, auth, "python")
    assert client.delete(f"{SKILLS}/{entry['id']}", headers=auth).status_code == 204
    assert client.get(SKILLS, headers=auth).json() == []
    r = client.delete(f"{SKILLS}/{entry['id']}", headers=auth)
    assert r.status_code == 404
    assert r.json()["code"] == "profile_skill_not_found"


def test_malformed_skill_entry_id(client: TestClient, auth, profile) -> None:
    assert client.delete(f"{SKILLS}/not-a-uuid", headers=auth).status_code == 422


def test_skill_limit(client: TestClient, auth, profile, skills, monkeypatch) -> None:
    monkeypatch.setattr(profiles_service, "MAX_SKILLS_PER_PROFILE", 2)
    add_skill(client, auth, "python")
    add_skill(client, auth, "sql")
    r = client.post(SKILLS, json={"skill": "docker"}, headers=auth)
    assert r.status_code == 422
    assert r.json()["code"] == "too_many_skills"


def test_profile_operations_never_change_the_vocabulary(
    client: TestClient, auth, profile, skills, db_session: Session
) -> None:
    add_skill(client, auth, "python")
    client.post(SKILLS, json={"skill": "brand new skill"}, headers=auth)
    assert db_session.scalar(select(func.count()).select_from(Skill)) == len(skills)


def test_guest_can_build_a_profile(client: TestClient, skills) -> None:
    guest = client.post("/api/v1/auth/guest").json()
    headers = {"Authorization": f"Bearer {guest['access_token']}"}
    assert (
        client.post(PROFILE, json={"career_stage": "student"}, headers=headers).status_code == 201
    )
    assert add_skill(client, headers, "react")["skill"]["slug"] == "react"


def test_candidate_facts_from_api_built_profile(
    client: TestClient, auth, skills, db_session: Session
) -> None:
    client.post(PROFILE, json=FULL_PROFILE, headers=auth)
    add_skill(client, auth, "python", proficiency=4)
    add_skill(client, auth, "postgres", proficiency=2)
    me = client.get("/api/v1/me", headers=auth).json()

    facts = profiles_service.get_candidate_facts(db_session, uuid.UUID(me["id"]))
    assert facts.skills == {"python": 4, "postgresql": 2}
    assert facts.career_stage == "career_shifter"
    assert facts.target_roles == ("Backend Engineer", "Data Engineer")
