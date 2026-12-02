"""OPT-IN end-to-end check with the real, locally cached model (no downloads: offline mode).

Skipped by default. Run with:
    $env:CAREERMATCH_REAL_MODEL = "1"; pytest backend -k real_model -s
"""

import os
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.jobs.seed import load_sample_jobs, seed_jobs
from app.modules.skills.service import load_seed_file, seed_skills
from app.shared.embeddings import override_embedder
from app.shared.embeddings.sentence_transformer import SentenceTransformerEmbedder
from tests.conftest import register_and_login

pytestmark = pytest.mark.skipif(
    os.environ.get("CAREERMATCH_REAL_MODEL") != "1",
    reason="set CAREERMATCH_REAL_MODEL=1 to run against the locally cached model",
)

RECS = "/api/v1/me/recommendations"


@pytest.fixture(scope="module")
def real_embedder() -> SentenceTransformerEmbedder:
    embedder = SentenceTransformerEmbedder(get_settings().embedding_model, allow_download=False)
    started = time.perf_counter()
    assert embedder.wait_until_ready(600), "model not cached locally"
    print(f"\n[perf] model load: {time.perf_counter() - started:.2f}s")
    return embedder


def test_real_model_semantics(real_embedder) -> None:
    def sim(a: str, b: str) -> float:
        x, y = real_embedder.embed([a, b])
        return sum(i * j for i, j in zip(x, y, strict=True))

    base = "Python backend developer building REST APIs"
    assert sim(base, "Backend engineer (Python) creating web services") > sim(base, "Pastry chef")
    assert sim("k8s cluster operations", "Kubernetes administration") > sim(
        "k8s cluster operations", "Watercolor painting"
    )
    # Deterministic for identical input.
    assert real_embedder.embed([base]) == real_embedder.embed([base])


def test_real_model_end_to_end_and_performance(
    client: TestClient, db_session: Session, real_embedder
) -> None:
    seed_skills(db_session, load_seed_file())
    seed_jobs(db_session, load_sample_jobs())
    override_embedder(real_embedder)

    headers = register_and_login(client, "realmodel@example.com")
    client.post(
        "/api/v1/me/profile",
        json={
            "career_stage": "career_shifter",
            "target_roles": ["Customer-facing tech role"],
            "current_title": "Call center agent",
            "summary": "Resolved customer tickets and troubleshooting calls every day.",
        },
        headers=headers,
    )

    started = time.perf_counter()
    first = client.get(RECS, params={"limit": 5, "include_ineligible": True}, headers=headers)
    cold = time.perf_counter() - started
    started = time.perf_counter()
    second = client.get(RECS, params={"limit": 5, "include_ineligible": True}, headers=headers)
    warm = time.perf_counter() - started
    print(f"[perf] 62 jobs: first request {cold:.2f}s (embeds all), repeat {warm:.2f}s (reuse)")

    assert first.json()["semantic"]["status"] == "available"
    assert first.json()["items"] == second.json()["items"]  # deterministic
    # No IT keywords in the profile, yet semantics surface support roles first.
    assert first.json()["items"][0]["job"]["category"] == "it_support"
    assert warm < 2.0
