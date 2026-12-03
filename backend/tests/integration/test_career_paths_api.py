"""Career roles (public) and career recommendations (caller's own profile) through API + DB."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.career_paths.engine import CAREER_SCORING_VERSION, DISCLAIMER
from app.modules.skills.service import load_seed_file, seed_skills
from tests.conftest import register_and_login

ROLES = "/api/v1/career-roles"
RECS = "/api/v1/me/career-recommendations"
PROFILE = "/api/v1/me/profile"


@pytest.fixture
def vocabulary(db_session: Session) -> None:
    seed_skills(db_session, load_seed_file())


def make_user(client: TestClient, email: str | None, profile: dict, skills: dict[str, int]):
    if email is None:
        token = client.post("/api/v1/auth/guest").json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
    else:
        headers = register_and_login(client, email)
    assert client.post(PROFILE, json=profile, headers=headers).status_code == 201
    for slug, level in skills.items():
        r = client.post(
            f"{PROFILE}/skills", json={"skill": slug, "proficiency": level}, headers=headers
        )
        assert r.status_code == 201, r.text
    return headers


BACKEND_GRAD = (
    {
        "career_stage": "fresh_graduate",
        "target_roles": ["Backend Engineer"],
        "field_of_study": "Computer Science",
    },
    {"python": 3, "sql": 3, "postgres": 2, "git": 2, "rest-api": 3},
)
SHIFTER = (
    {
        "career_stage": "career_shifter",
        "current_title": "Customer Service Representative",
        "years_experience": 5,
        "target_roles": ["IT Support Specialist"],
        "field_of_study": "Tourism Management",
    },
    {"customer-service": 4, "communication": 4, "problem-solving": 3, "excel": 3},
)


# --- public catalogue ------------------------------------------------------------------------


def test_list_roles_is_public_sorted_and_paginated(client: TestClient, vocabulary) -> None:
    r = client.get(ROLES)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] >= 15
    names = [i["name"] for i in body["items"]]
    assert names == sorted(names)
    backend = next(i for i in body["items"] if i["slug"] == "backend-developer")
    python = next(c for c in backend["core_skills"] if c["slug"] == "python")
    assert (python["name"], python["level"]) == ("Python", 3)
    assert {"slug": "java", "name": "Java"} in python["alternatives"]  # any backend language

    page = client.get(ROLES, params={"limit": 5, "offset": 5}).json()
    assert [i["name"] for i in page["items"]] == names[5:10]
    assert page["total"] == body["total"]


def test_list_roles_filters(client: TestClient, vocabulary) -> None:
    data = client.get(ROLES, params=[("category", "data"), ("category", "ai_ml")]).json()
    assert {i["category"] for i in data["items"]} == {"data", "ai_ml"}
    assert data["total"] == 5
    found = client.get(ROLES, params={"q": "SOC analyst"}).json()
    assert [i["slug"] for i in found["items"]] == ["cybersecurity-analyst"]
    assert client.get(ROLES, params={"q": "pastry chef"}).json()["total"] == 0


@pytest.mark.parametrize(
    "params", [{"limit": 0}, {"limit": 101}, {"offset": -1}, {"category": "astronomy"}]
)
def test_list_roles_rejects_invalid_params(client: TestClient, params: dict) -> None:
    assert client.get(ROLES, params=params).status_code == 422


def test_role_detail(client: TestClient, vocabulary) -> None:
    r = client.get(f"{ROLES}/machine-learning-engineer")
    assert r.status_code == 200
    role = r.json()
    assert role["name"] == "Machine Learning Engineer"
    assert role["entry_friendly"] is False
    assert {"slug": "data-scientist", "name": "Data Scientist"} in role["stepping_stones"]
    assert role["learning_steps"][0]["skills"][0] == {"slug": "python", "name": "Python"}
    assert role["responsibilities"] and role["certifications"] and role["also_known_as"]


@pytest.mark.parametrize(
    ("slug", "status"), [("astronaut", 404), ("Backend-Developer", 422), ("..%2Fetc", 404)]
)
def test_role_detail_unknown_or_malformed(client: TestClient, slug: str, status: int) -> None:
    r = client.get(f"{ROLES}/{slug}")
    assert r.status_code in {status, 404}
    if r.status_code == 404 and slug == "astronaut":
        assert r.json()["code"] == "career_role_not_found"


# --- personal recommendations ----------------------------------------------------------------


def test_requires_authentication_and_a_profile(client: TestClient, vocabulary) -> None:
    assert client.get(RECS).status_code == 401
    assert client.get(f"{RECS}/backend-developer").status_code == 401
    headers = register_and_login(client, "noprofile@example.com")
    for url in (RECS, f"{RECS}/backend-developer"):
        r = client.get(url, headers=headers)
        assert r.status_code == 404
        assert r.json()["code"] == "profile_not_found"


def test_fresh_graduate_backend_persona(client: TestClient, vocabulary) -> None:
    headers = make_user(client, "grad@example.com", *BACKEND_GRAD)
    body = client.get(RECS, headers=headers).json()
    assert body["scoring_version"] == CAREER_SCORING_VERSION
    assert body["disclaimer"] == DISCLAIMER
    assert body["evaluated"] >= 15 and body["total"] == body["evaluated"]
    top = body["items"][0]
    assert top["role"]["slug"] == "backend-developer"
    assert top["readiness"] == "ready_now"
    assert top["fit_score"] <= top["potential_score"] <= 100
    assert {"slug": "postgresql", "name": "PostgreSQL"} in top["matched_skills"]
    assert len(top["strengths"]) <= 3 and len(top["skill_gaps"]) <= 5
    scores = [i["fit_score"] for i in body["items"]]
    assert scores == sorted(scores, reverse=True)


def test_career_shifter_persona(client: TestClient, vocabulary) -> None:
    headers = make_user(client, "shifter@example.com", *SHIFTER)
    items = client.get(RECS, headers=headers).json()["items"]
    assert items[0]["role"]["slug"] == "it-support-specialist"
    detail = client.get(f"{RECS}/it-support-specialist", headers=headers).json()
    transferable = next(c for c in detail["components"] if c["name"] == "transferable")
    assert transferable["status"] == "scored" and transferable["score"] > 0


def test_student_persona_with_stepping_stone(client: TestClient, vocabulary) -> None:
    profile = {
        "career_stage": "student",
        "target_roles": ["Data Scientist"],
        "field_of_study": "Business Administration",
    }
    headers = make_user(
        client, "student@example.com", profile, {"excel": 3, "sql": 3, "data-analysis": 3}
    )
    detail = client.get(f"{RECS}/data-scientist", headers=headers).json()
    assert detail["stepping_stone"]["slug"] == "data-analyst"
    assert detail["stepping_stone"]["fit_score"] > detail["fit_score"]


def test_experienced_persona(client: TestClient, vocabulary) -> None:
    profile = {
        "career_stage": "experienced",
        "current_title": "Systems Administrator",
        "years_experience": 8,
    }
    skills = {"linux": 5, "networking": 4, "bash": 4, "problem-solving": 4, "azure": 3}
    headers = make_user(client, "sysadmin@example.com", profile, skills)
    items = client.get(RECS, headers=headers).json()["items"]
    assert items[0]["role"]["slug"] == "systems-administrator"
    assert items[0]["fit_level"] == "strong"


def test_detail_breakdown_is_consistent_with_the_list(client: TestClient, vocabulary) -> None:
    headers = make_user(client, "grad@example.com", *BACKEND_GRAD)
    listed = client.get(RECS, headers=headers).json()["items"][1]
    detail = client.get(f"{RECS}/{listed['role']['slug']}", headers=headers).json()
    assert detail["fit_score"] == listed["fit_score"]
    assert detail["potential_score"] == listed["potential_score"]
    assert sum(c["contribution"] for c in detail["components"]) == pytest.approx(
        detail["fit_score"], abs=0.1
    )
    assert detail["learning_plan"] and detail["next_steps"]
    assert detail["role"]["learning_steps"]
    assert 0 < detail["data_completeness"] <= 1


def test_minimal_profile_is_unrated_not_penalised(client: TestClient, vocabulary) -> None:
    headers = make_user(client, None, {"career_stage": "student"}, {})  # a guest
    body = client.get(RECS, headers=headers).json()
    assert body["data_completeness"] == 0
    assert {i["fit_level"] for i in body["items"]} == {"unrated"}
    assert all(i["fit_score"] == 0 for i in body["items"])


def test_filters_pagination_and_invalid_params(client: TestClient, vocabulary) -> None:
    headers = make_user(client, "grad@example.com", *BACKEND_GRAD)
    every = client.get(RECS, params={"limit": 50}, headers=headers).json()["items"]
    page = client.get(RECS, params={"limit": 3, "offset": 2}, headers=headers).json()
    assert [i["role"]["slug"] for i in page["items"]] == [i["role"]["slug"] for i in every[2:5]]
    data = client.get(RECS, params={"category": "data"}, headers=headers).json()
    assert data["total"] == 2 and {i["role"]["category"] for i in data["items"]} == {"data"}
    for params in ({"limit": 0}, {"limit": 51}, {"category": "nope"}):
        assert client.get(RECS, params=params, headers=headers).status_code == 422
    r = client.get(f"{RECS}/astronaut", headers=headers)
    assert r.status_code == 404 and r.json()["code"] == "career_role_not_found"


def test_results_follow_profile_changes(client: TestClient, vocabulary) -> None:
    headers = make_user(client, "grad@example.com", *BACKEND_GRAD)
    before = client.get(RECS, headers=headers).json()["items"][0]["role"]["slug"]
    r = client.patch(
        PROFILE,
        json={"target_roles": ["Data Analyst"], "field_of_study": "Statistics"},
        headers=headers,
    )
    assert r.status_code == 200
    for slug, level in {"excel": 4, "data-analysis": 3, "statistics": 3}.items():
        client.post(
            f"{PROFILE}/skills", json={"skill": slug, "proficiency": level}, headers=headers
        )
    after = client.get(RECS, headers=headers).json()["items"][0]["role"]["slug"]
    assert (before, after) == ("backend-developer", "data-analyst")


def test_each_user_is_scored_on_their_own_profile_only(client: TestClient, vocabulary) -> None:
    grad = make_user(client, "grad@example.com", *BACKEND_GRAD)
    shifter = make_user(client, "shifter@example.com", *SHIFTER)
    alone = client.get(RECS, headers=grad).json()
    # Supplying another identity anywhere but the token changes nothing.
    other = client.get(RECS, params={"user_id": "x"}, headers=grad | {"X-User-Id": "x"}).json()
    assert other == alone
    assert alone["items"][0]["role"]["slug"] == "backend-developer"
    assert client.get(RECS, headers=shifter).json()["items"][0]["role"]["slug"] == (
        "it-support-specialist"
    )
    # Deleting one account doesn't affect the other.
    assert client.delete("/api/v1/me", headers=shifter).status_code == 204
    assert client.get(RECS, headers=shifter).status_code == 401
    assert client.get(RECS, headers=grad).json() == alone
