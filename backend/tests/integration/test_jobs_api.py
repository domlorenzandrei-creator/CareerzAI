"""Public job browsing: listing, detail, filters, search, sorting, pagination, privacy."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.jobs import service as jobs_service
from app.modules.jobs.schemas import SAMPLE_NOTICE, JobCreate
from tests.conftest import ADMIN_EMAIL, job_payload

JOBS = "/api/v1/jobs"

SUMMARY_KEYS = {
    "id", "title", "company_name", "category", "location", "work_mode", "employment_type",
    "seniority", "min_years_experience", "salary_min", "salary_max", "salary_currency", "source",
    "is_sample", "listing_notice", "created_at", "description_snippet", "required_skills",
    "nice_to_have_skills",
}  # fmt: skip
DETAIL_KEYS = (SUMMARY_KEYS - {"description_snippet"}) | {
    "description", "min_education_level", "external_url", "updated_at",
}  # fmt: skip


@pytest.fixture
def catalogue(db_session: Session, skills) -> dict[str, dict]:
    """Five active jobs (one external) + one inactive job."""
    specs = {
        "backend": job_payload(
            title="Python Backend Engineer",
            company_name="Kalinaw Systems",
            location="Manila, Philippines",
            salary_min=40000, salary_max=60000, salary_currency="PHP",
            required_skills=[{"skill": "python", "min_proficiency": 2}, {"skill": "postgres"}],
            nice_to_have_skills=[{"skill": "docker"}],
        ),
        "frontend": job_payload(
            title="React Frontend Developer",
            company_name="Paperkite EdTech",
            category="frontend", work_mode="hybrid", seniority="mid",
            location="Cebu City, Philippines", min_years_experience=3,
            salary_min=3000, salary_max=4000, salary_currency="USD",
            required_skills=[{"skill": "react"}],
        ),
        "analyst": job_payload(
            title="Data Analyst Intern",
            description="Help analysts build reports and dashboards from sales data. " * 2,
            category="data", work_mode="onsite", seniority="intern",
            employment_type="internship", location="Manila, Philippines",
            required_skills=[{"skill": "sql"}], nice_to_have_skills=[{"skill": "python"}],
        ),
        "platform": job_payload(
            title="Senior Platform Engineer",
            category="cloud_devops", seniority="senior", min_years_experience=6,
            location="Remote (Asia-Pacific)",
            salary_min=150000, salary_max=200000, salary_currency="PHP",
            required_skills=[{"skill": "docker"}, {"skill": "python"}],
        ),
        "external": job_payload(
            title="SQL Developer",
            company_name="Real Employer Inc",
            source="external", external_url="https://example.com/careers/123",
            required_skills=[{"skill": "sql"}],
        ),
        "hidden": job_payload(title="Hidden Role", is_active=False),
    }  # fmt: skip
    created = {}
    for name, payload in specs.items():
        job = jobs_service.create_job(db_session, JobCreate(**payload))
        created[name] = {"id": str(job.id), "title": job.title}
    return created


def titles(r) -> list[str]:
    assert r.status_code == 200, r.text
    return [j["title"] for j in r.json()["items"]]


def ids_for(catalogue, *names) -> set[str]:
    return {catalogue[n]["title"] for n in names}


# --- listing & detail ------------------------------------------------------------------------


def test_list_shows_active_jobs_only_with_envelope(client: TestClient, catalogue) -> None:
    r = client.get(JOBS)  # no token needed
    body = r.json()
    assert r.status_code == 200
    assert set(body) == {"items", "total", "limit", "offset", "notice"}
    assert body["total"] == 5
    assert (body["limit"], body["offset"]) == (20, 0)
    assert "Hidden Role" not in titles(r)
    assert body["notice"] == SAMPLE_NOTICE
    for item in body["items"]:
        assert set(item) == SUMMARY_KEYS  # nothing admin-only or user-related


def test_sample_and_external_jobs_are_labelled(client: TestClient, catalogue) -> None:
    sample = client.get(f"{JOBS}/{catalogue['backend']['id']}").json()
    assert (sample["source"], sample["is_sample"]) == ("sample", True)
    assert "not a real job opening" in sample["listing_notice"]
    assert sample["external_url"] is None

    external = client.get(f"{JOBS}/{catalogue['external']['id']}").json()
    assert (external["source"], external["is_sample"]) == ("external", False)
    assert external["external_url"] == "https://example.com/careers/123"
    assert "Verify" in external["listing_notice"]


def test_detail(client: TestClient, catalogue) -> None:
    r = client.get(f"{JOBS}/{catalogue['backend']['id']}")
    assert r.status_code == 200
    body = r.json()
    assert set(body) == DETAIL_KEYS
    assert [(s["skill"]["slug"], s["min_proficiency"]) for s in body["required_skills"]] == [
        ("postgresql", None),
        ("python", 2),
    ]
    assert [s["skill"]["slug"] for s in body["nice_to_have_skills"]] == ["docker"]


def test_detail_hides_inactive_and_unknown_jobs(client: TestClient, catalogue) -> None:
    for job_id in (catalogue["hidden"]["id"], str(uuid.uuid4())):
        r = client.get(f"{JOBS}/{job_id}")
        assert r.status_code == 404
        assert r.json()["code"] == "job_not_found"
    assert client.get(f"{JOBS}/not-a-uuid").status_code == 422


def test_summary_lists_skill_names(client: TestClient, catalogue) -> None:
    items = {j["title"]: j for j in client.get(JOBS).json()["items"]}
    assert items["Python Backend Engineer"]["required_skills"] == ["PostgreSQL", "Python"]
    assert items["Python Backend Engineer"]["nice_to_have_skills"] == ["Docker"]


# --- filters ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"category": "frontend"}, {"frontend"}),
        ({"category": ["data", "cloud_devops"]}, {"analyst", "platform"}),
        ({"work_mode": "hybrid"}, {"frontend"}),
        ({"employment_type": "internship"}, {"analyst"}),
        ({"seniority": ["mid", "senior"]}, {"frontend", "platform"}),
        ({"skills": "postgres"}, {"backend"}),  # alias accepted
        ({"skills": ["python", "docker"]}, {"backend", "platform"}),  # must have ALL
        ({"skills": ["python", "react"]}, set()),
        ({"location": "manila"}, {"backend", "analyst"}),  # case-insensitive substring
        ({"company": "kalinaw"}, {"backend"}),
        ({"source": "external"}, {"external"}),
        ({"source": "sample", "category": "backend"}, {"backend"}),
        ({"max_years_experience": 2}, {"backend", "analyst", "external"}),
        ({"min_salary": 100000, "currency": "PHP"}, {"platform"}),
        ({"min_salary": 3500, "currency": "usd"}, {"frontend"}),
        ({"location": "100%"}, set()),  # wildcard treated literally
    ],
)
def test_filters(client: TestClient, catalogue, params: dict, expected: set[str]) -> None:
    r = client.get(JOBS, params=params)
    assert set(titles(r)) == ids_for(catalogue, *expected)
    assert r.json()["total"] == len(expected)


@pytest.mark.parametrize(
    ("params", "code"),
    [
        ({"skills": "basket weaving"}, "unknown_skill"),
        ({"min_salary": 1000}, "validation_error"),
        ({"category": "astronomy"}, "validation_error"),
        ({"limit": 0}, "validation_error"),
        ({"limit": 101}, "validation_error"),
        ({"sort": "random"}, "validation_error"),
        ({"q": "x" * 201}, "validation_error"),
    ],
)
def test_invalid_filters(client: TestClient, catalogue, params: dict, code: str) -> None:
    r = client.get(JOBS, params=params)
    assert r.status_code == 422
    assert r.json()["code"] == code


# --- search ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("react", {"frontend"}),
        ("analysts", {"analyst"}),  # stemming: analysts ~ analyst
        ("dashboards", {"analyst"}),  # matches description text
        ("kalinaw", {"backend"}),  # matches company name
        ('"platform engineer"', {"platform"}),  # phrase
        ("engineer -platform", {"backend"}),  # exclusion
        ("zzzznotaword", set()),
    ],
)
def test_full_text_search(client: TestClient, catalogue, q: str, expected: set[str]) -> None:
    assert set(titles(client.get(JOBS, params={"q": q}))) == ids_for(catalogue, *expected)


@pytest.mark.parametrize("q", ["c++ & | ! ( )", "' OR 1=1 --", "\\", ":*"])
def test_search_handles_hostile_input(client: TestClient, catalogue, q: str) -> None:
    assert client.get(JOBS, params={"q": q}).status_code == 200


def test_title_matches_rank_above_description_matches(
    client: TestClient, db_session: Session, catalogue
) -> None:
    jobs_service.create_job(
        db_session,
        JobCreate(**job_payload(
            title="Office Coordinator",
            description="Coordinate schedules; occasionally help the React team with demos.",
        )),
    )  # fmt: skip
    ranked = titles(client.get(JOBS, params={"q": "react"}))
    assert ranked == ["React Frontend Developer", "Office Coordinator"]


# --- sorting & pagination --------------------------------------------------------------------


def test_sort_by_title(client: TestClient, catalogue) -> None:
    got = titles(client.get(JOBS, params={"sort": "title"}))
    assert got == sorted(got, key=str.lower)  # PostgreSQL's collation ignores case


def test_sort_by_salary_puts_unknown_salaries_last(client: TestClient, catalogue) -> None:
    high = client.get(JOBS, params={"sort": "salary_high"}).json()["items"]
    assert [j["salary_max"] for j in high] == [200000, 60000, 4000, None, None]
    low = client.get(JOBS, params={"sort": "salary_low"}).json()["items"]
    assert [j["salary_min"] for j in low] == [3000, 40000, 150000, None, None]


def test_pagination_is_stable_and_complete(client: TestClient, catalogue) -> None:
    seen = []
    for offset in (0, 2, 4):
        body = client.get(JOBS, params={"limit": 2, "offset": offset, "sort": "title"}).json()
        assert body["total"] == 5
        assert (body["limit"], body["offset"]) == (2, offset)
        seen += [j["id"] for j in body["items"]]
    assert len(seen) == len(set(seen)) == 5
    beyond = client.get(JOBS, params={"offset": 50}).json()
    assert (beyond["items"], beyond["total"], beyond["notice"]) == ([], 5, None)


# --- privacy ---------------------------------------------------------------------------------


def test_public_responses_never_contain_user_data(
    client: TestClient, catalogue, admin_headers
) -> None:
    created = client.post("/api/v1/admin/jobs", json=job_payload(), headers=admin_headers)
    assert created.status_code == 201
    me = client.get("/api/v1/me", headers=admin_headers).json()
    for r in (client.get(JOBS), client.get(f"{JOBS}/{created.json()['id']}")):
        assert ADMIN_EMAIL not in r.text
        assert me["id"] not in r.text
        for field in ("user", "email", "created_by", "is_admin", "source_key", "is_active"):
            assert f'"{field}"' not in r.text
