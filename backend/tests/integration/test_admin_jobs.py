"""Admin catalogue management: authorization, create/update validation, data integrity."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.jobs.models import JobSkill
from app.modules.skills.models import Skill
from app.modules.users.service import set_admin
from tests.conftest import ADMIN_EMAIL, job_payload, register_and_login

ADMIN_JOBS = "/api/v1/admin/jobs"
PUBLIC_JOBS = "/api/v1/jobs"


def create(client: TestClient, headers: dict, **overrides) -> dict:
    r = client.post(ADMIN_JOBS, json=job_payload(**overrides), headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def skill_slugs(job: dict, kind: str) -> list[str]:
    return [s["skill"]["slug"] for s in job[kind]]


# --- authorization ---------------------------------------------------------------------------


def test_anonymous_cannot_manage_jobs(client: TestClient, skills) -> None:
    assert client.post(ADMIN_JOBS, json=job_payload()).status_code == 401
    assert client.get(ADMIN_JOBS).status_code == 401


def test_regular_users_and_guests_cannot_create_jobs(client: TestClient, skills) -> None:
    member = register_and_login(client, "member@example.com")
    guest = {"Authorization": f"Bearer {client.post('/api/v1/auth/guest').json()['access_token']}"}
    for headers in (member, guest):
        r = client.post(ADMIN_JOBS, json=job_payload(), headers=headers)
        assert r.status_code == 403
        assert r.json() == {"detail": "Administrator access required", "code": "admin_required"}
    assert client.get(PUBLIC_JOBS).json()["total"] == 0


def test_revoking_admin_takes_effect_immediately(
    client: TestClient, admin_headers, skills, db_session: Session
) -> None:
    create(client, admin_headers)
    set_admin(db_session, ADMIN_EMAIL, False)
    assert client.post(ADMIN_JOBS, json=job_payload(), headers=admin_headers).status_code == 403


def test_guests_can_never_be_admins(db_session: Session) -> None:
    with pytest.raises(IntegrityError) as exc_info:
        db_session.execute(
            text(
                "INSERT INTO users (is_guest, is_admin, expires_at) "
                "VALUES (true, true, now() + interval '1 hour')"
            )
        )
    assert "ck_users_guest_not_admin" in str(exc_info.value.orig)


def test_set_admin_unknown_email(db_session: Session) -> None:
    from app.core.exceptions import NotFoundError

    with pytest.raises(NotFoundError):
        set_admin(db_session, "nobody@example.com", True)


# --- create ----------------------------------------------------------------------------------


def test_create_job(client: TestClient, admin_headers, skills) -> None:
    job = create(
        client,
        admin_headers,
        title="  Backend Engineer  ",
        location="Manila",
        salary_min=40000,
        salary_max=60000,
        salary_currency="php",
        source_key="sample:test:1",
        required_skills=[{"skill": "Python", "min_proficiency": 3}, {"skill": "postgres"}],
        nice_to_have_skills=[{"skill": "docker"}],
    )
    assert job["title"] == "Backend Engineer"
    assert job["salary_currency"] == "PHP"
    assert (job["is_active"], job["source_key"], job["is_sample"]) == (True, "sample:test:1", True)
    assert skill_slugs(job, "required_skills") == ["postgresql", "python"]
    assert skill_slugs(job, "nice_to_have_skills") == ["docker"]

    public = client.get(f"{PUBLIC_JOBS}/{job['id']}").json()
    assert public["title"] == "Backend Engineer"
    assert "is_active" not in public


def test_create_external_job(client: TestClient, admin_headers, skills) -> None:
    job = create(
        client, admin_headers, source="external", external_url="https://example.com/jobs/9"
    )
    assert (job["source"], job["is_sample"]) == ("external", False)


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"required_skills": [{"skill": "telepathy"}]}, "unknown_skill"),
        (  # alias and slug name the same skill
            {"required_skills": [{"skill": "postgres"}, {"skill": "postgresql"}]},
            "duplicate_skill",
        ),
        (
            {"required_skills": [{"skill": "python"}], "nice_to_have_skills": [{"skill": "py"}]},
            "duplicate_skill",
        ),
        ({"required_skills": []}, "validation_error"),
        ({"salary_min": 5, "salary_max": 1, "salary_currency": "USD"}, "validation_error"),
        ({"source": "external"}, "validation_error"),
        ({"source": "external", "external_url": "http://x.com/j"}, "validation_error"),
        ({"description": "short"}, "validation_error"),
        ({"user_id": str(uuid.uuid4())}, "validation_error"),
    ],
)
def test_create_validation(
    client: TestClient, admin_headers, skills, db_session: Session, overrides: dict, code: str
) -> None:
    r = client.post(ADMIN_JOBS, json=job_payload(**overrides), headers=admin_headers)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == code
    assert db_session.scalar(select(func.count()).select_from(Skill)) == len(skills)


def test_source_key_must_be_unique(client: TestClient, admin_headers, skills) -> None:
    create(client, admin_headers, source_key="sample:dup")
    r = client.post(ADMIN_JOBS, json=job_payload(source_key="sample:dup"), headers=admin_headers)
    assert r.status_code == 409
    assert r.json()["code"] == "source_key_taken"


# --- update ----------------------------------------------------------------------------------


def test_update_scalars_and_search_index(client: TestClient, admin_headers, skills) -> None:
    job = create(client, admin_headers)
    r = client.patch(
        f"{ADMIN_JOBS}/{job['id']}",
        json={"title": "Quantum Billing Engineer", "location": "Cebu"},
        headers=admin_headers,
    )
    assert r.status_code == 200
    assert (r.json()["title"], r.json()["location"]) == ("Quantum Billing Engineer", "Cebu")
    # The generated search column follows the new title automatically:
    hits = client.get(PUBLIC_JOBS, params={"q": "quantum"}).json()["items"]
    assert [h["id"] for h in hits] == [job["id"]]


def test_empty_patch_is_a_no_op(client: TestClient, admin_headers, skills) -> None:
    job = create(client, admin_headers)
    r = client.patch(f"{ADMIN_JOBS}/{job['id']}", json={}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["title"] == job["title"]


@pytest.mark.parametrize(
    ("patch", "code"),
    [
        ({"salary_currency": None}, "invalid_job"),  # amount would lose its currency
        ({"salary_min": 999999}, "invalid_job"),  # above stored salary_max
        ({"source": "external"}, "invalid_job"),  # no external_url stored
        ({"title": None}, "validation_error"),
        ({"required_skills": []}, "validation_error"),
        ({"is_admin": True}, "validation_error"),
    ],
)
def test_update_validates_merged_state(
    client: TestClient, admin_headers, skills, patch: dict, code: str
) -> None:
    job = create(client, admin_headers, salary_min=100, salary_max=200, salary_currency="USD")
    r = client.patch(f"{ADMIN_JOBS}/{job['id']}", json=patch, headers=admin_headers)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == code
    after = client.get(f"{ADMIN_JOBS}/{job['id']}", headers=admin_headers).json()
    assert (after["salary_min"], after["salary_currency"], after["source"]) == (
        100,
        "USD",
        "sample",
    )


def test_switch_to_external_with_url(client: TestClient, admin_headers, skills) -> None:
    job = create(client, admin_headers)
    r = client.patch(
        f"{ADMIN_JOBS}/{job['id']}",
        json={"source": "external", "external_url": "https://example.com/j/1"},
        headers=admin_headers,
    )
    assert r.status_code == 200
    assert r.json()["is_sample"] is False


def test_replace_skill_lists(
    client: TestClient, admin_headers, skills, db_session: Session
) -> None:
    job = create(
        client,
        admin_headers,
        required_skills=[{"skill": "python"}],
        nice_to_have_skills=[{"skill": "docker"}],
    )
    url = f"{ADMIN_JOBS}/{job['id']}"

    # Replace only required: nice-to-have is kept.
    r = client.patch(url, json={"required_skills": [{"skill": "sql"}]}, headers=admin_headers)
    assert skill_slugs(r.json(), "required_skills") == ["sql"]
    assert skill_slugs(r.json(), "nice_to_have_skills") == ["docker"]

    # Moving a skill into required while it's still nice-to-have is rejected.
    r = client.patch(url, json={"required_skills": [{"skill": "docker"}]}, headers=admin_headers)
    assert r.status_code == 422
    assert r.json()["code"] == "duplicate_skill"

    # Swapping both lists in one request works (rows are deleted before re-insert).
    r = client.patch(
        url,
        json={"required_skills": [{"skill": "docker"}], "nice_to_have_skills": [{"skill": "sql"}]},
        headers=admin_headers,
    )
    assert r.status_code == 200, r.text
    assert skill_slugs(r.json(), "required_skills") == ["docker"]
    assert skill_slugs(r.json(), "nice_to_have_skills") == ["sql"]
    count = db_session.scalar(
        select(func.count()).select_from(JobSkill).where(JobSkill.job_id == uuid.UUID(job["id"]))
    )
    assert count == 2


def test_deactivate_unpublishes(client: TestClient, admin_headers, skills) -> None:
    job = create(client, admin_headers)
    url = f"{ADMIN_JOBS}/{job['id']}"
    assert client.patch(url, json={"is_active": False}, headers=admin_headers).status_code == 200

    assert client.get(f"{PUBLIC_JOBS}/{job['id']}").status_code == 404
    assert client.get(PUBLIC_JOBS).json()["total"] == 0
    assert client.get(url, headers=admin_headers).json()["is_active"] is False

    all_jobs = client.get(ADMIN_JOBS, headers=admin_headers).json()
    assert all_jobs["total"] == 1
    inactive = client.get(ADMIN_JOBS, params={"is_active": False}, headers=admin_headers).json()
    assert [j["id"] for j in inactive["items"]] == [job["id"]]
    active = client.get(ADMIN_JOBS, params={"is_active": True}, headers=admin_headers).json()
    assert active["total"] == 0


def test_update_unknown_job(client: TestClient, admin_headers) -> None:
    r = client.patch(f"{ADMIN_JOBS}/{uuid.uuid4()}", json={"title": "x"}, headers=admin_headers)
    assert r.status_code == 404
    assert r.json()["code"] == "job_not_found"


# --- database-level integrity ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("category", "source", "url", "constraint"),
    [
        ("backend", "external", None, "ck_jobs_external_url_iff_external"),
        ("backend", "sample", "https://x.io", "ck_jobs_external_url_iff_external"),
        ("backend", "external", "ftp://x.io", "ck_jobs_external_url_https"),
        ("backend", "scraped", None, "ck_jobs_source"),
        ("gardening", "sample", None, "ck_jobs_category"),
    ],
)
def test_job_source_constraints(
    db_session: Session, category: str, source: str, url: str | None, constraint: str
) -> None:
    """The database itself refuses unlabelled or mislabelled listings, even via raw SQL."""
    sql = text(
        "INSERT INTO jobs (title, company_name, description, category, work_mode, "
        "employment_type, seniority, source, external_url) "
        "VALUES ('t', 'c', 'd', :category, 'remote', 'full_time', 'entry', :source, :url)"
    )
    with pytest.raises(IntegrityError) as exc_info:
        db_session.execute(sql, {"category": category, "source": source, "url": url})
    assert constraint in str(exc_info.value.orig)


def test_skill_used_by_a_job_cannot_be_deleted(
    client: TestClient, admin_headers, skills, db_session: Session
) -> None:
    create(client, admin_headers, required_skills=[{"skill": "react"}])
    with pytest.raises(IntegrityError) as exc_info:
        db_session.execute(text("DELETE FROM skills WHERE slug = 'react'"))
    assert "fk_job_skills_skill_id_skills" in str(exc_info.value.orig)
