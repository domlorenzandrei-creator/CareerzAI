"""Semantic layer with a real database and an injected fake model (no torch, no network)."""

import logging
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.modules.jobs import service as jobs_service
from app.modules.jobs.models import JobEmbedding
from app.modules.jobs.schemas import JobCreate
from app.modules.profiles.models import ProfileEmbedding
from app.shared.embeddings import override_embedder
from tests.conftest import job_payload, register_and_login
from tests.fakes import FakeEmbedder

RECS = "/api/v1/me/recommendations"
PROFILE = "/api/v1/me/profile"
SECRET_SUMMARY = "Confidential: I am leaving my employer Zyxwvut Holdings next month."


@pytest.fixture
def catalogue(db_session: Session, skills) -> dict[str, uuid.UUID]:
    specs = {
        "backend": job_payload(
            title="Backend Developer",
            description="Build Python REST APIs on PostgreSQL for a logistics platform. " * 2,
            required_skills=[{"skill": "python"}, {"skill": "sql"}],
        ),
        "frontend": job_payload(
            title="React UI Engineer",
            category="frontend",
            description="Craft accessible React interfaces and design systems for web apps. " * 2,
            required_skills=[{"skill": "react"}, {"skill": "python"}],
        ),
        "ops": job_payload(
            title="Docker Platform Engineer",
            category="cloud_devops",
            description="Run containers and deployment pipelines for many teams. " * 2,
            required_skills=[{"skill": "docker"}],
        ),
    }
    return {
        name: jobs_service.create_job(db_session, JobCreate(**spec)).id
        for name, spec in specs.items()
    }


def make_candidate(client: TestClient, email: str, **profile) -> dict[str, str]:
    headers = register_and_login(client, email)
    body = {
        "career_stage": "fresh_graduate",
        "target_roles": ["Backend Engineer"],
        "summary": "Python developer who builds REST APIs with PostgreSQL.",
    } | profile
    assert client.post(PROFILE, json=body, headers=headers).status_code == 201
    for skill in ("python", "sql"):
        client.post(f"{PROFILE}/skills", json={"skill": skill, "proficiency": 3}, headers=headers)
    return headers


def count(db: Session, model, *where) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where))


def semantic_part(detail: dict) -> dict:
    return next(c for c in detail["components"] if c["name"] == "semantic")


# --- migration -------------------------------------------------------------------------------


def test_embedding_tables_and_vector_index(db_session: Session) -> None:
    indexdef = db_session.execute(
        text("SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_job_embeddings_embedding_hnsw'")
    ).scalar_one()
    assert "USING hnsw" in indexdef and "vector_cosine_ops" in indexdef
    for table in ("job_embeddings", "profile_embeddings"):
        column_type = db_session.execute(
            text(
                "SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
                "WHERE attrelid = CAST(:t AS regclass) AND attname = 'embedding'"
            ),
            {"t": table},
        ).scalar_one()
        assert column_type == "vector(384)"


# --- job embeddings: reuse & refresh ---------------------------------------------------------


def test_job_embeddings_are_reused_and_refreshed_on_change(
    db_session: Session, catalogue, fake_embedder: FakeEmbedder, client: TestClient, admin_headers
) -> None:
    jobs = jobs_service.list_jobs_for_matching(db_session)
    assert jobs_service.refresh_job_embeddings(db_session, jobs, fake_embedder) == 3
    assert jobs_service.refresh_job_embeddings(db_session, jobs, fake_embedder) == 0  # reused

    # An admin edit that changes the text makes exactly that job stale.
    r = client.patch(
        f"/api/v1/admin/jobs/{catalogue['ops']}",
        json={"title": "Kubernetes Platform Engineer"},
        headers=admin_headers,
    )
    assert r.status_code == 200
    jobs = jobs_service.list_jobs_for_matching(db_session)
    assert jobs_service.refresh_job_embeddings(db_session, jobs, fake_embedder) == 1
    # Edits that don't change the embedded text (e.g. salary) don't trigger re-embedding.
    client.patch(
        f"/api/v1/admin/jobs/{catalogue['ops']}",
        json={"salary_min": 1, "salary_max": 2, "salary_currency": "USD"},
        headers=admin_headers,
    )
    jobs = jobs_service.list_jobs_for_matching(db_session)
    assert jobs_service.refresh_job_embeddings(db_session, jobs, fake_embedder) == 0
    assert jobs_service.refresh_job_embeddings(db_session, jobs, fake_embedder, force=True) == 3
    assert count(db_session, JobEmbedding) == 3  # upserted, never duplicated


def test_job_embedding_deleted_with_job(db_session: Session, catalogue, fake_embedder) -> None:
    jobs_service.refresh_job_embeddings(
        db_session, jobs_service.list_jobs_for_matching(db_session), fake_embedder
    )
    db_session.execute(text("DELETE FROM jobs WHERE id = :id"), {"id": catalogue["ops"]})
    assert count(db_session, JobEmbedding, JobEmbedding.job_id == catalogue["ops"]) == 0


def test_only_jobs_being_recommended_are_embedded(
    client: TestClient, db_session: Session, catalogue, fake_embedder
) -> None:
    headers = make_candidate(client, "narrow@example.com")
    client.get(RECS, params={"category": "frontend"}, headers=headers)
    assert count(db_session, JobEmbedding) == 1


# --- recommendations with semantics ----------------------------------------------------------


def test_recommendations_include_semantic_scores(
    client: TestClient, catalogue, fake_embedder
) -> None:
    headers = make_candidate(client, "sem@example.com")
    page = client.get(RECS, params={"include_ineligible": True}, headers=headers).json()
    assert page["semantic"]["status"] == "available"
    assert page["semantic"]["model"] == FakeEmbedder.model_name

    detail = client.get(f"{RECS}/{catalogue['backend']}", headers=headers).json()
    part = semantic_part(detail)
    assert part["status"] == "scored"
    assert part["label"] == "Semantic similarity"
    assert "text similarity" in part["reasons"][0]
    assert sum(c["contribution"] for c in detail["components"]) == pytest.approx(
        detail["compatibility_score"], abs=0.1
    )


def test_related_job_scores_higher_semantically_than_unrelated(
    client: TestClient, catalogue, fake_embedder
) -> None:
    headers = make_candidate(client, "rel@example.com")
    related = semantic_part(client.get(f"{RECS}/{catalogue['backend']}", headers=headers).json())
    unrelated = semantic_part(client.get(f"{RECS}/{catalogue['ops']}", headers=headers).json())
    assert related["score"] > unrelated["score"]


def test_semantic_does_not_change_eligibility(client: TestClient, catalogue, fake_embedder) -> None:
    headers = make_candidate(client, "elig@example.com")
    params = {"include_ineligible": True}
    with_sem = client.get(RECS, params=params, headers=headers).json()
    override_embedder(None)
    without = client.get(RECS, params=params, headers=headers).json()
    status = lambda page: {i["job"]["id"]: i["eligibility"]["status"] for i in page["items"]}  # noqa: E731
    assert status(with_sem) == status(without)
    assert without["semantic"]["status"] == "disabled"


def test_responses_never_contain_vectors(client: TestClient, catalogue, fake_embedder) -> None:
    headers = make_candidate(client, "leak@example.com")
    bodies = [
        client.get(RECS, params={"include_ineligible": True}, headers=headers).json(),
        client.get(f"{RECS}/{catalogue['backend']}", headers=headers).json(),
        client.get(PROFILE, headers=headers).json(),
    ]

    def longest_number_list(value) -> int:
        if isinstance(value, dict):
            return max((longest_number_list(v) for v in value.values()), default=0)
        if isinstance(value, list):
            numbers = sum(isinstance(v, int | float) for v in value)
            return max([numbers, *(longest_number_list(v) for v in value)])
        return 0

    for body in bodies:
        assert longest_number_list(body) < 10
        assert "embedding" not in str(body).lower()


# --- candidate embedding: own profile only, reuse & refresh ----------------------------------


def _profile_embedding_count(db: Session, email: str) -> int:
    return db.execute(
        text(
            "SELECT count(*) FROM profile_embeddings pe "
            "JOIN candidate_profiles cp ON cp.id = pe.profile_id "
            "JOIN users u ON u.id = cp.user_id WHERE u.email = :email"
        ),
        {"email": email},
    ).scalar_one()


def test_profile_embedding_is_reused_then_refreshed_after_edits(
    client: TestClient, db_session: Session, catalogue, fake_embedder: FakeEmbedder
) -> None:
    headers = make_candidate(client, "reuse@example.com")
    client.get(RECS, headers=headers)
    after_first = fake_embedder.texts_embedded  # 1 profile + 3 jobs
    assert after_first == 4
    client.get(RECS, headers=headers)
    assert fake_embedder.texts_embedded == after_first  # nothing recomputed

    client.post(f"{PROFILE}/skills", json={"skill": "docker", "proficiency": 2}, headers=headers)
    client.get(RECS, headers=headers)
    assert fake_embedder.texts_embedded == after_first + 1  # only the changed profile
    assert _profile_embedding_count(db_session, "reuse@example.com") == 1  # upserted in place


def test_profile_text_changes_change_the_semantic_score(
    client: TestClient, catalogue, fake_embedder
) -> None:
    headers = make_candidate(client, "pivot@example.com")
    url = f"{RECS}/{catalogue['ops']}"
    before = semantic_part(client.get(url, headers=headers).json())["score"]
    client.patch(
        PROFILE,
        json={"target_roles": ["Docker Platform Engineer"], "summary": "I run containers."},
        headers=headers,
    )
    after = semantic_part(client.get(url, headers=headers).json())["score"]
    assert after > before


def test_candidate_embeddings_are_per_user_and_never_shared(
    client: TestClient, db_session: Session, catalogue, fake_embedder
) -> None:
    alice = make_candidate(client, "alice@example.com")
    make_candidate(client, "bob@example.com", target_roles=["Frontend Developer"])
    client.get(RECS, headers=alice)
    assert _profile_embedding_count(db_session, "alice@example.com") == 1
    assert _profile_embedding_count(db_session, "bob@example.com") == 0  # Bob's never touched


def test_profile_embedding_deleted_with_user(
    client: TestClient, db_session: Session, catalogue, fake_embedder
) -> None:
    headers = make_candidate(client, "gone@example.com")
    client.get(RECS, headers=headers)
    db_session.execute(text("DELETE FROM users WHERE email = 'gone@example.com'"))
    assert count(db_session, ProfileEmbedding) == 0


# --- fallbacks -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("embedder_status", "expected"),
    [("unavailable", "unavailable"), ("not_loaded", "warming_up"), ("loading", "warming_up")],
)
def test_model_problems_fall_back_to_rules_only(
    client: TestClient, db_session: Session, catalogue, embedder_status, expected
) -> None:
    headers = make_candidate(client, f"{embedder_status}@example.com")
    override_embedder(None)
    baseline = client.get(f"{RECS}/{catalogue['backend']}", headers=headers).json()

    broken = FakeEmbedder(status=embedder_status)
    override_embedder(broken)
    r = client.get(f"{RECS}/{catalogue['backend']}", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["semantic"]["status"] == expected
    assert "rule-based" in body["semantic"]["detail"]
    part = semantic_part(body)
    assert (part["status"], part["score"], part["contribution"]) == ("unknown", None, 0)
    # Exactly the rules-only result: no fake/misleading semantic value sneaks in.
    assert body["compatibility_score"] == baseline["compatibility_score"]
    assert count(db_session, JobEmbedding) == count(db_session, ProfileEmbedding) == 0
    if expected == "warming_up":
        assert broken.start_loading_calls == 1  # loading triggered, request didn't wait


def test_profile_without_text_reports_no_profile_text(
    client: TestClient, catalogue, fake_embedder
) -> None:
    headers = register_and_login(client, "blank@example.com")
    client.post(PROFILE, json={"career_stage": "student"}, headers=headers)
    body = client.get(RECS, headers=headers).json()
    assert body["semantic"]["status"] == "no_profile_text"
    assert "target roles" in body["semantic"]["detail"]


# --- privacy ---------------------------------------------------------------------------------


def test_semantic_layer_never_logs_profile_or_job_text(
    client: TestClient, catalogue, fake_embedder, caplog
) -> None:
    caplog.set_level(logging.DEBUG)
    headers = make_candidate(client, "quiet@example.com", summary=SECRET_SUMMARY)
    client.get(RECS, headers=headers)
    assert "Embedded" in caplog.text  # counts are logged…
    assert "Zyxwvut" not in caplog.text  # …content never is
    assert "logistics platform" not in caplog.text
