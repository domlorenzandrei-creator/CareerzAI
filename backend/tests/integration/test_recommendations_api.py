"""Recommendation endpoints through the real API + DB (caller's own profile only)."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.jobs import service as jobs_service
from app.modules.jobs.schemas import JobCreate
from app.modules.jobs.seed import load_sample_jobs, seed_jobs
from app.modules.recommendations.engine import DISCLAIMER, SCORING_VERSION
from app.modules.skills.service import load_seed_file, seed_skills
from tests.conftest import job_payload, register_and_login

RECS = "/api/v1/me/recommendations"
PROFILE = "/api/v1/me/profile"

BACKEND_PROFILE = {
    "career_stage": "fresh_graduate",
    "target_roles": ["Backend Engineer"],
    "education_level": "bachelor",
    "location": "Manila, Philippines",
    "preferred_work_mode": "remote",
}


@pytest.fixture
def catalogue(db_session: Session, skills) -> dict[str, str]:
    specs = {
        "junior_backend": job_payload(
            title="Junior Backend Engineer",
            required_skills=[{"skill": "python"}, {"skill": "sql"}, {"skill": "postgresql"}],
            nice_to_have_skills=[{"skill": "docker"}],
        ),
        "mid_backend": job_payload(
            title="Backend Engineer",
            seniority="mid",
            min_years_experience=0.5,
            required_skills=[{"skill": "python"}, {"skill": "docker"}],
        ),
        "senior_backend": job_payload(
            title="Senior Backend Engineer",
            seniority="senior",
            min_years_experience=6,
            required_skills=[{"skill": "python"}],
        ),
        "frontend": job_payload(
            title="React Developer", category="frontend", required_skills=[{"skill": "react"}]
        ),
        "inactive": job_payload(title="Hidden Backend Role", is_active=False),
    }
    return {
        name: str(jobs_service.create_job(db_session, JobCreate(**spec)).id)
        for name, spec in specs.items()
    }


def make_user(client: TestClient, email: str, profile: dict, skills: list[tuple[str, int]]):
    headers = register_and_login(client, email)
    assert client.post(PROFILE, json=profile, headers=headers).status_code == 201
    for slug, level in skills:
        r = client.post(
            f"{PROFILE}/skills", json={"skill": slug, "proficiency": level}, headers=headers
        )
        assert r.status_code == 201, r.text
    return headers


@pytest.fixture
def backend_dev(client: TestClient, skills) -> dict[str, str]:
    return make_user(
        client, "dev@example.com", BACKEND_PROFILE, [("python", 3), ("sql", 3), ("postgres", 3)]
    )


def titles(body: dict) -> list[str]:
    return [item["job"]["title"] for item in body["items"]]


# --- listing ---------------------------------------------------------------------------------


def test_requires_a_profile(client: TestClient, catalogue) -> None:
    headers = register_and_login(client, "noprofile@example.com")
    for url in (RECS, f"{RECS}/{catalogue['junior_backend']}"):
        r = client.get(url, headers=headers)
        assert r.status_code == 404
        assert r.json()["code"] == "profile_not_found"


def test_ranked_recommendations(client: TestClient, catalogue, backend_dev) -> None:
    r = client.get(RECS, headers=backend_dev)
    assert r.status_code == 200
    body = r.json()
    assert body["evaluated"] == 4  # active jobs only
    assert body["ineligible"] == 2  # senior (experience) + frontend (no skill overlap)
    assert body["total"] == 2
    assert titles(body) == ["Junior Backend Engineer", "Backend Engineer"]
    assert body["disclaimer"] == DISCLAIMER
    assert body["scoring_version"] == SCORING_VERSION
    assert "not a real job opening" in body["notice"]

    top, second = body["items"]
    assert top["eligibility"]["status"] == "eligible"
    assert second["eligibility"]["status"] == "stretch"
    assert top["compatibility_score"] > second["compatibility_score"]
    assert top["potential_score"] >= top["compatibility_score"]
    assert top["match_level"] == "strong"
    assert set(top) == {
        "job", "eligibility", "compatibility_score", "potential_score", "match_level",
        "summary", "strengths", "skill_gaps", "saved", "feedback",
    }  # fmt: skip
    assert top["saved"] is False and top["feedback"] is None
    assert top["job"]["is_sample"] is True
    assert [g["name"] for g in top["skill_gaps"]] == ["Docker"]


def test_include_ineligible_lists_them_last_with_reasons(
    client: TestClient, catalogue, backend_dev
) -> None:
    body = client.get(RECS, params={"include_ineligible": True}, headers=backend_dev).json()
    assert body["total"] == 4
    statuses = [i["eligibility"]["status"] for i in body["items"]]
    assert statuses[-2:] == ["ineligible", "ineligible"]
    reasons = {
        i["job"]["title"]: {r["code"] for r in i["eligibility"]["reasons"]}
        for i in body["items"]
        if i["eligibility"]["status"] == "ineligible"
    }
    assert "experience_gap" in reasons["Senior Backend Engineer"]
    assert reasons["React Developer"] == {"no_required_skills"}


def test_filters_and_pagination(client: TestClient, catalogue, backend_dev) -> None:
    all_items = client.get(RECS, params={"include_ineligible": True}, headers=backend_dev).json()
    threshold = all_items["items"][0]["compatibility_score"] - 0.1
    strong = client.get(RECS, params={"min_score": threshold}, headers=backend_dev).json()
    assert titles(strong) == ["Junior Backend Engineer"]

    frontend = client.get(
        RECS, params={"category": "frontend", "include_ineligible": True}, headers=backend_dev
    ).json()
    assert titles(frontend) == ["React Developer"]

    page2 = client.get(
        RECS, params={"limit": 1, "offset": 1, "include_ineligible": True}, headers=backend_dev
    ).json()
    assert page2["total"] == 4
    assert titles(page2) == [all_items["items"][1]["job"]["title"]]


@pytest.mark.parametrize(
    "params", [{"limit": 0}, {"limit": 51}, {"min_score": 101}, {"category": "x"}]
)
def test_invalid_params(client: TestClient, backend_dev, params: dict) -> None:
    assert client.get(RECS, params=params, headers=backend_dev).status_code == 422


# --- detail ----------------------------------------------------------------------------------


def test_detail_breakdown_is_consistent(client: TestClient, catalogue, backend_dev) -> None:
    r = client.get(f"{RECS}/{catalogue['junior_backend']}", headers=backend_dev)
    assert r.status_code == 200
    body = r.json()
    names = [c["name"] for c in body["components"]]
    assert names == [
        "skills", "proficiency", "experience", "seniority", "education", "location",
        "work_mode", "role_relevance", "salary", "semantic",
    ]  # fmt: skip
    # Semantic matching is off in this test: reported as such, contributes nothing.
    assert body["semantic"]["status"] == "disabled"
    semantic_part = next(c for c in body["components"] if c["name"] == "semantic")
    assert (semantic_part["status"], semantic_part["contribution"]) == ("unknown", 0)
    contributions = sum(c["contribution"] for c in body["components"])
    assert contributions == pytest.approx(body["compatibility_score"], abs=0.1)
    known = [c for c in body["components"] if c["status"] == "scored"]
    assert sum(c["effective_weight"] for c in known) == pytest.approx(1.0, abs=0.001)
    salary = next(c for c in body["components"] if c["name"] == "salary")
    assert (salary["status"], salary["score"], salary["contribution"]) == ("unknown", None, 0)
    assert body["data_completeness"] < 1
    assert body["disclaimer"] == DISCLAIMER
    assert any("desired salary" in s for s in body["suggestions"])
    assert body["job"]["description"]


def test_detail_explains_ineligible_jobs(client: TestClient, catalogue, backend_dev) -> None:
    body = client.get(f"{RECS}/{catalogue['senior_backend']}", headers=backend_dev).json()
    assert body["eligibility"]["status"] == "ineligible"
    assert body["summary"].startswith(f"{body['match_level'].capitalize()} match")
    assert "Not eligible" in body["summary"]


def test_detail_unknown_inactive_and_malformed(client: TestClient, catalogue, backend_dev) -> None:
    for job_id in (catalogue["inactive"], str(uuid.uuid4())):
        r = client.get(f"{RECS}/{job_id}", headers=backend_dev)
        assert r.status_code == 404
        assert r.json()["code"] == "job_not_found"
    assert client.get(f"{RECS}/nope", headers=backend_dev).status_code == 422


# --- isolation & freshness -------------------------------------------------------------------


def test_each_user_gets_results_for_their_own_profile_only(
    client: TestClient, catalogue, backend_dev
) -> None:
    frontend_dev = make_user(
        client,
        "fe@example.com",
        {"career_stage": "fresh_graduate", "target_roles": ["Frontend Developer"]},
        [("react", 4)],
    )
    mine = client.get(RECS, headers=backend_dev).json()
    theirs = client.get(RECS, headers=frontend_dev).json()
    assert titles(mine) == ["Junior Backend Engineer", "Backend Engineer"]
    assert titles(theirs) == ["React Developer"]

    # Passing someone else's id anywhere changes nothing.
    me = client.get("/api/v1/me", headers=backend_dev).json()
    sneaky = client.get(RECS, params={"user_id": me["id"]}, headers=frontend_dev).json()
    assert titles(sneaky) == ["React Developer"]
    detail = client.get(f"{RECS}/{catalogue['frontend']}", headers=frontend_dev).json()
    assert detail["eligibility"]["status"] == "eligible"


def test_recommendations_reflect_profile_changes(
    client: TestClient, catalogue, backend_dev
) -> None:
    url = f"{RECS}/{catalogue['junior_backend']}"
    before = client.get(url, headers=backend_dev).json()
    client.post(
        f"{PROFILE}/skills", json={"skill": "docker", "proficiency": 3}, headers=backend_dev
    )
    after = client.get(url, headers=backend_dev).json()
    assert after["compatibility_score"] > before["compatibility_score"]
    assert after["skill_gaps"] == []


def test_guests_get_recommendations(client: TestClient, catalogue) -> None:
    token = client.post("/api/v1/auth/guest").json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    client.post(PROFILE, json={"career_stage": "student"}, headers=headers)
    body = client.get(RECS, headers=headers).json()
    assert body["evaluated"] == 4
    # No skills yet: skills are unknown, so nothing becomes ineligible for that reason.
    assert all(
        "no_required_skills" not in {r["code"] for r in i["eligibility"]["reasons"]}
        for i in client.get(RECS, params={"include_ineligible": True}, headers=headers).json()[
            "items"
        ]
    )


# --- realistic personas on the full sample dataset -------------------------------------------


@pytest.fixture
def sample_catalogue(db_session: Session) -> None:
    seed_skills(db_session, load_seed_file())
    seed_jobs(db_session, load_sample_jobs())


def test_persona_student_data_analyst(client: TestClient, sample_catalogue) -> None:
    headers = make_user(
        client,
        "student@example.com",
        {
            "career_stage": "student",
            "target_roles": ["Data Analyst"],
            "location": "Manila, Philippines",
        },
        [("sql", 3), ("excel", 3), ("python", 2), ("data visualization", 2)],
    )
    items = client.get(RECS, params={"limit": 5}, headers=headers).json()["items"]
    assert items and all(i["job"]["category"] in {"data", "ai_ml"} for i in items)
    assert items[0]["job"]["seniority"] in {"intern", "entry"}
    everything = client.get(RECS, params={"limit": 50}, headers=headers).json()["items"]
    assert all(i["job"]["seniority"] in {"intern", "entry"} for i in everything)


def test_persona_experienced_devops(client: TestClient, sample_catalogue) -> None:
    headers = make_user(
        client,
        "ops@example.com",
        {
            "career_stage": "experienced",
            "years_experience": 7,
            "current_title": "DevOps Engineer",
            "target_roles": ["Senior DevOps Engineer"],
            "preferred_work_mode": "remote",
        },
        [
            ("docker", 5),
            ("kubernetes", 4),
            ("ci/cd", 4),
            ("linux", 5),
            ("terraform", 4),
            ("aws", 4),
        ],
    )
    items = client.get(RECS, params={"limit": 3}, headers=headers).json()["items"]
    assert items[0]["job"]["title"] == "Senior DevOps Engineer"
    assert all(i["job"]["category"] == "cloud_devops" for i in items)
    assert all(i["job"]["employment_type"] != "internship" for i in items)


def test_persona_career_shifter_is_never_offered_senior_roles(
    client: TestClient, sample_catalogue
) -> None:
    headers = make_user(
        client,
        "shifter@example.com",
        {
            "career_stage": "career_shifter",
            "years_experience": 8,
            "current_title": "High School Teacher",
            "target_roles": ["Backend Engineer"],
        },
        [("python", 3), ("sql", 3), ("fastapi", 2), ("rest api", 2)],
    )
    items = client.get(RECS, params={"limit": 50}, headers=headers).json()["items"]
    assert items[0]["job"]["category"] == "backend"
    assert all(i["job"]["seniority"] in {"intern", "entry", "mid"} for i in items)
    assert all(i["job"]["employment_type"] != "internship" for i in items)
