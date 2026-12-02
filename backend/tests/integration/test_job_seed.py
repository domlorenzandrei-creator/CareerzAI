"""Seeding the full synthetic dataset into the (rolled-back) test database."""

from collections import Counter

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.jobs.models import Job
from app.modules.jobs.schemas import SAMPLE_NOTICE
from app.modules.jobs.seed import load_sample_jobs, seed_jobs
from app.modules.skills.service import load_seed_file, seed_skills


def seed_everything(db: Session) -> list:
    seed_skills(db, load_seed_file())
    jobs = load_sample_jobs()
    result = seed_jobs(db, jobs)
    assert (result.created, result.updated, result.unchanged) == (len(jobs), 0, 0)
    return jobs


def test_full_seed_is_idempotent(db_session: Session) -> None:
    jobs = seed_everything(db_session)
    again = seed_jobs(db_session, jobs)
    assert (again.created, again.updated, again.unchanged) == (0, 0, len(jobs))


def test_seed_updates_changed_listings_but_keeps_admin_deactivation(db_session: Session) -> None:
    jobs = seed_everything(db_session)
    target = db_session.scalar(select(Job).where(Job.source_key == jobs[0].source_key))
    target.is_active = False  # an admin unpublished it
    db_session.commit()

    changed = [jobs[0].model_copy(update={"title": "Renamed Sample Role"}), *jobs[1:]]
    result = seed_jobs(db_session, changed)
    assert (result.created, result.updated, result.unchanged) == (0, 1, len(jobs) - 1)
    db_session.refresh(target)
    assert target.title == "Renamed Sample Role"
    assert target.is_active is False


def test_seeded_catalogue_is_browsable_and_labelled(
    client: TestClient, db_session: Session
) -> None:
    jobs = seed_everything(db_session)
    body = client.get("/api/v1/jobs", params={"limit": 100}).json()
    assert body["total"] == len(jobs)
    assert body["notice"] == SAMPLE_NOTICE
    assert all(item["is_sample"] for item in body["items"])
    assert len(Counter(item["category"] for item in body["items"])) >= 8

    # Realistic searches return relevant sample jobs.
    hits = client.get("/api/v1/jobs", params={"q": "kubernetes"}).json()["items"]
    assert hits and all(h["category"] in {"cloud_devops", "backend"} for h in hits)
    sec = client.get("/api/v1/jobs", params={"category": "cybersecurity"}).json()
    assert sec["total"] >= 5
    interns = client.get("/api/v1/jobs", params={"employment_type": "internship"}).json()
    assert interns["total"] >= 3
