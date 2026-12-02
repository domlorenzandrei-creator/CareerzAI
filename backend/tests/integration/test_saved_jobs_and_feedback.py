"""Saved jobs and recommendation feedback: behaviour, isolation, cascades."""

import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.jobs import service as jobs_service
from app.modules.jobs.schemas import JobCreate, JobUpdate
from app.modules.recommendations.models import RecommendationFeedback
from app.modules.saved_jobs.models import SavedJob
from tests.conftest import job_payload, register_and_login

SAVED = "/api/v1/me/saved-jobs"
RECS = "/api/v1/me/recommendations"
PROFILE = "/api/v1/me/profile"


@pytest.fixture
def jobs(db_session: Session, skills) -> dict[str, str]:
    specs = {
        "a": job_payload(title="Junior Backend Engineer", required_skills=[{"skill": "python"}]),
        "b": job_payload(title="Backend Engineer", required_skills=[{"skill": "python"}]),
        "c": job_payload(title="Data Engineer", required_skills=[{"skill": "sql"}]),
        "inactive": job_payload(title="Hidden Role", is_active=False),
    }
    return {
        k: str(jobs_service.create_job(db_session, JobCreate(**v)).id) for k, v in specs.items()
    }


@pytest.fixture
def alice(client: TestClient, skills) -> dict[str, str]:
    headers = register_and_login(client, "alice@example.com")
    profile = {"career_stage": "fresh_graduate", "target_roles": ["Backend Engineer"]}
    assert client.post(PROFILE, json=profile, headers=headers).status_code == 201
    for slug in ("python", "sql"):
        client.post(f"{PROFILE}/skills", json={"skill": slug, "proficiency": 3}, headers=headers)
    return headers


@pytest.fixture
def bob(client: TestClient) -> dict[str, str]:
    return register_and_login(client, "bob@example.com")


def guest(client: TestClient) -> dict[str, str]:
    return {"Authorization": f"Bearer {client.post('/api/v1/auth/guest').json()['access_token']}"}


# --- saved jobs ------------------------------------------------------------------------------


def test_save_list_and_unsave(client: TestClient, db_session: Session, jobs, alice) -> None:
    assert client.get(SAVED, headers=alice).json()["total"] == 0
    r = client.put(f"{SAVED}/{jobs['a']}", headers=alice)
    assert r.status_code == 201
    assert r.json()["job"]["id"] == jobs["a"] and r.json()["available"] is True
    assert client.put(f"{SAVED}/{jobs['a']}", headers=alice).status_code == 200  # idempotent
    client.put(f"{SAVED}/{jobs['b']}", headers=alice)
    # One test = one transaction, where now() is constant: give the bookmarks distinct times.
    db_session.execute(
        update(SavedJob)
        .where(SavedJob.job_id == uuid.UUID(jobs["a"]))
        .values(created_at=func.now() - timedelta(minutes=5))
    )

    body = client.get(SAVED, headers=alice).json()
    assert body["total"] == 2
    assert [i["job"]["id"] for i in body["items"]] == [jobs["b"], jobs["a"]]  # newest first
    assert "not a real job opening" in body["notice"]
    assert client.get(SAVED, params={"limit": 1, "offset": 1}, headers=alice).json()[
        "items"
    ][0]["job"]["id"] == jobs["a"]  # fmt: skip

    assert client.delete(f"{SAVED}/{jobs['a']}", headers=alice).status_code == 204
    r = client.delete(f"{SAVED}/{jobs['a']}", headers=alice)
    assert r.status_code == 404 and r.json()["code"] == "saved_job_not_found"
    assert client.get(SAVED, headers=alice).json()["total"] == 1


def test_only_active_existing_jobs_can_be_saved(client: TestClient, jobs, alice) -> None:
    for job_id in (jobs["inactive"], str(uuid.uuid4())):
        r = client.put(f"{SAVED}/{job_id}", headers=alice)
        assert r.status_code == 404 and r.json()["code"] == "job_not_found"
    assert client.put(f"{SAVED}/not-a-uuid", headers=alice).status_code == 422


def test_unpublished_saved_job_stays_listed_as_unavailable(
    client: TestClient, db_session: Session, jobs, alice
) -> None:
    client.put(f"{SAVED}/{jobs['a']}", headers=alice)
    jobs_service.update_job(db_session, uuid.UUID(jobs["a"]), JobUpdate(is_active=False))
    item = client.get(SAVED, headers=alice).json()["items"][0]
    assert item["available"] is False


def test_saved_jobs_are_private(client: TestClient, jobs, alice, bob) -> None:
    client.put(f"{SAVED}/{jobs['a']}", headers=alice)
    assert client.get(SAVED, headers=bob).json()["total"] == 0
    # Bob can't remove Alice's bookmark: for him it simply isn't saved.
    assert client.delete(f"{SAVED}/{jobs['a']}", headers=bob).status_code == 404
    assert client.get(SAVED, headers=alice).json()["total"] == 1
    # Saving the same job is independent per user.
    assert client.put(f"{SAVED}/{jobs['a']}", headers=bob).status_code == 201
    g = guest(client)
    assert client.get(SAVED, headers=g).json()["total"] == 0
    assert client.put(f"{SAVED}/{jobs['b']}", headers=g).status_code == 201


def test_saved_job_limit(client: TestClient, db_session: Session, jobs, alice, monkeypatch) -> None:
    monkeypatch.setattr("app.modules.saved_jobs.service.MAX_SAVED_JOBS", 2)
    client.put(f"{SAVED}/{jobs['a']}", headers=alice)
    client.put(f"{SAVED}/{jobs['b']}", headers=alice)
    r = client.put(f"{SAVED}/{jobs['c']}", headers=alice)
    assert r.status_code == 422 and r.json()["code"] == "too_many_saved_jobs"
    assert client.put(f"{SAVED}/{jobs['a']}", headers=alice).status_code == 200  # re-save OK


def test_saved_flag_appears_in_recommendations(client: TestClient, jobs, alice) -> None:
    client.put(f"{SAVED}/{jobs['a']}", headers=alice)
    items = {i["job"]["id"]: i for i in client.get(RECS, headers=alice).json()["items"]}
    assert items[jobs["a"]]["saved"] is True and items[jobs["b"]]["saved"] is False
    assert client.get(f"{RECS}/{jobs['a']}", headers=alice).json()["saved"] is True


def test_db_enforces_one_bookmark_per_user_and_job(
    db_session: Session, jobs, alice, client: TestClient
) -> None:
    user_id = uuid.UUID(client.get("/api/v1/me", headers=alice).json()["id"])
    db_session.add(SavedJob(user_id=user_id, job_id=uuid.UUID(jobs["a"])))
    db_session.flush()
    db_session.add(SavedJob(user_id=user_id, job_id=uuid.UUID(jobs["a"])))
    with pytest.raises(IntegrityError, match="uq_saved_jobs_user_id_job_id"):
        db_session.flush()
    db_session.rollback()


# --- feedback --------------------------------------------------------------------------------


def test_not_relevant_hides_a_job_until_feedback_is_removed(
    client: TestClient, jobs, alice
) -> None:
    before = client.get(RECS, headers=alice).json()
    assert jobs["a"] in [i["job"]["id"] for i in before["items"]]

    r = client.put(
        f"{RECS}/{jobs['a']}/feedback",
        json={"verdict": "not_relevant", "reason": "too_junior"},
        headers=alice,
    )
    assert r.status_code == 200
    assert r.json()["verdict"] == "not_relevant" and r.json()["reason"] == "too_junior"

    after = client.get(RECS, headers=alice).json()
    assert jobs["a"] not in [i["job"]["id"] for i in after["items"]]
    assert after["dismissed"] == 1 and after["total"] == before["total"] - 1
    shown = client.get(RECS, params={"include_dismissed": True}, headers=alice).json()
    item = next(i for i in shown["items"] if i["job"]["id"] == jobs["a"])
    assert item["feedback"]["verdict"] == "not_relevant"
    # Feedback never changes the score.
    original = next(i for i in before["items"] if i["job"]["id"] == jobs["a"])
    assert item["compatibility_score"] == original["compatibility_score"]

    assert client.delete(f"{RECS}/{jobs['a']}/feedback", headers=alice).status_code == 204
    assert client.get(RECS, headers=alice).json()["dismissed"] == 0
    r = client.delete(f"{RECS}/{jobs['a']}/feedback", headers=alice)
    assert r.status_code == 404 and r.json()["code"] == "feedback_not_found"


def test_feedback_can_be_changed_and_shows_in_detail(client: TestClient, jobs, alice) -> None:
    url = f"{RECS}/{jobs['b']}/feedback"
    client.put(url, json={"verdict": "not_relevant", "reason": "location"}, headers=alice)
    r = client.put(url, json={"verdict": "relevant"}, headers=alice)
    assert r.json() == r.json() | {"verdict": "relevant", "reason": None}
    detail = client.get(f"{RECS}/{jobs['b']}", headers=alice).json()
    assert detail["feedback"]["verdict"] == "relevant"
    assert jobs["b"] in [i["job"]["id"] for i in client.get(RECS, headers=alice).json()["items"]]


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"verdict": "love_it"},
        {"verdict": "relevant", "reason": "salary"},  # reasons only explain not_relevant
        {"verdict": "not_relevant", "reason": "boring"},
        {"verdict": "relevant", "user_id": str(uuid.uuid4())},
    ],
)
def test_invalid_feedback_is_rejected(client: TestClient, jobs, alice, body: dict) -> None:
    assert client.put(f"{RECS}/{jobs['a']}/feedback", json=body, headers=alice).status_code == 422


def test_feedback_needs_an_active_job(client: TestClient, jobs, alice) -> None:
    for job_id in (jobs["inactive"], str(uuid.uuid4())):
        r = client.put(f"{RECS}/{job_id}/feedback", json={"verdict": "relevant"}, headers=alice)
        assert r.status_code == 404


def test_feedback_is_private(client: TestClient, jobs, alice, bob) -> None:
    client.put(f"{RECS}/{jobs['a']}/feedback", json={"verdict": "not_relevant"}, headers=alice)
    assert client.delete(f"{RECS}/{jobs['a']}/feedback", headers=bob).status_code == 404
    profile = {"career_stage": "fresh_graduate", "target_roles": ["Backend Engineer"]}
    client.post(PROFILE, json=profile, headers=bob)
    client.post(f"{PROFILE}/skills", json={"skill": "python", "proficiency": 3}, headers=bob)
    bobs = client.get(RECS, headers=bob).json()
    assert bobs["dismissed"] == 0
    assert all(i["feedback"] is None for i in bobs["items"])
    assert jobs["a"] in [i["job"]["id"] for i in bobs["items"]]


# --- deletion --------------------------------------------------------------------------------


def test_account_deletion_removes_saved_jobs_and_feedback(
    client: TestClient, db_session: Session, jobs, alice, bob
) -> None:
    for headers in (alice, bob):
        client.put(f"{SAVED}/{jobs['a']}", headers=headers)
        client.put(f"{RECS}/{jobs['a']}/feedback", json={"verdict": "relevant"}, headers=headers)
    assert client.delete("/api/v1/me", headers=alice).status_code == 204

    def count(model) -> int:
        return db_session.scalar(select(func.count()).select_from(model))

    assert count(SavedJob) == 1 and count(RecommendationFeedback) == 1  # only Bob's remain
    assert client.get(SAVED, headers=bob).json()["total"] == 1
