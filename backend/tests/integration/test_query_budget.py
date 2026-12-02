"""SQL statement budgets per endpoint: guards against N+1 queries creeping in.

Counts are measured on the full sample catalogue (62 jobs) with more rows than any page shows,
and must not grow with the number of items returned.
"""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.modules.jobs.seed import load_sample_jobs, seed_jobs
from app.modules.skills.service import load_seed_file, seed_skills
from tests.conftest import register_and_login


@pytest.fixture
def counted(client: TestClient, db_session: Session, fake_embedder):
    seed_skills(db_session, load_seed_file())
    seed_jobs(db_session, load_sample_jobs())
    headers = register_and_login(client, "budget@example.com")
    profile = {"career_stage": "fresh_graduate", "target_roles": ["Backend Developer"]}
    client.post("/api/v1/me/profile", json=profile, headers=headers)
    for slug in ("python", "sql", "git", "docker", "react"):
        client.post(
            "/api/v1/me/profile/skills", json={"skill": slug, "proficiency": 3}, headers=headers
        )
    job_ids = [j["id"] for j in client.get("/api/v1/jobs", params={"limit": 30}).json()["items"]]
    for job_id in job_ids[:25]:
        client.put(f"/api/v1/me/saved-jobs/{job_id}", headers=headers)
        client.put(
            f"/api/v1/me/recommendations/{job_id}/feedback",
            json={"verdict": "relevant"},
            headers=headers,
        )
    client.get("/api/v1/me/recommendations", headers=headers)  # first call embeds everything

    statements = {"n": 0}

    def count(*_args, **_kwargs) -> None:
        statements["n"] += 1

    connection = db_session.connection()
    event.listen(connection, "before_cursor_execute", count)

    def measure(url: str) -> int:
        statements["n"] = 0
        response = client.get(url, headers=headers)
        assert response.status_code == 200, response.text
        return statements["n"]

    yield measure, job_ids
    event.remove(connection, "before_cursor_execute", count)


BUDGETS = [
    ("/api/v1/jobs?limit=50", 4),
    ("/api/v1/jobs/{job}", 3),
    ("/api/v1/me/profile", 4),
    ("/api/v1/me/recommendations?limit=50&include_dismissed=true", 14),
    ("/api/v1/me/recommendations/{job}", 14),
    ("/api/v1/me/saved-jobs?limit=50", 6),
    ("/api/v1/me/career-recommendations?limit=50", 8),
    ("/api/v1/me/career-recommendations/backend-developer", 8),
    ("/api/v1/career-roles", 2),
]


@pytest.mark.parametrize(("url", "budget"), BUDGETS)
def test_endpoint_stays_within_query_budget(counted, url: str, budget: int) -> None:
    measure, job_ids = counted
    used = measure(url.format(job=job_ids[0]))
    assert used <= budget, f"{url} ran {used} SQL statements (budget {budget})"


def test_list_cost_does_not_grow_with_page_size(counted) -> None:
    measure: Callable[[str], int] = counted[0]
    for url in ("/api/v1/jobs?limit={n}", "/api/v1/me/saved-jobs?limit={n}"):
        assert measure(url.format(n=2)) == measure(url.format(n=25))
