"""Career-fit semantic similarity through the API (deterministic fake embedder)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.career_paths import semantic
from app.modules.skills.service import load_seed_file, seed_skills
from app.shared.embeddings import override_embedder
from tests.conftest import register_and_login
from tests.fakes import FakeEmbedder

RECS = "/api/v1/me/career-recommendations"


@pytest.fixture(autouse=True)
def _fresh_role_cache():
    semantic.clear_cache()
    yield
    semantic.clear_cache()


@pytest.fixture
def user(client: TestClient, db_session: Session) -> dict[str, str]:
    seed_skills(db_session, load_seed_file())
    headers = register_and_login(client, "sem@example.com")
    profile = {
        "career_stage": "career_shifter",
        "current_title": "Call Center Agent",
        "summary": "I resolve customer support tickets and troubleshoot computers and networks.",
    }
    assert client.post("/api/v1/me/profile", json=profile, headers=headers).status_code == 201
    return headers


def semantic_component(detail: dict) -> dict:
    return next(c for c in detail["components"] if c["name"] == "semantic")


def test_semantic_component_takes_part_when_the_model_is_ready(
    client: TestClient, user, fake_embedder: FakeEmbedder
) -> None:
    page = client.get(RECS, headers=user).json()
    assert page["semantic"]["status"] == "available"
    detail = client.get(f"{RECS}/it-support-specialist", headers=user).json()
    component = semantic_component(detail)
    assert component["status"] == "scored"
    assert "text similarity" in component["reasons"][0]
    assert detail["semantic"]["model"] == fake_embedder.model_name


def test_role_vectors_are_embedded_once_per_process(
    client: TestClient, user, fake_embedder: FakeEmbedder
) -> None:
    client.get(RECS, headers=user)
    first = fake_embedder.texts_embedded  # the profile + every role
    client.get(RECS, headers=user)
    client.get(f"{RECS}/data-analyst", headers=user)
    assert fake_embedder.texts_embedded == first


def test_rules_only_when_disabled_or_warming_up(client: TestClient, user) -> None:
    disabled = client.get(f"{RECS}/it-support-specialist", headers=user).json()
    assert disabled["semantic"]["status"] == "disabled"
    assert semantic_component(disabled)["status"] == "unknown"

    override_embedder(FakeEmbedder(status="loading"))
    warming = client.get(f"{RECS}/it-support-specialist", headers=user).json()
    assert warming["semantic"]["status"] == "warming_up"
    assert warming["fit_score"] == disabled["fit_score"]


def test_profile_without_text_reports_no_profile_text(
    client: TestClient, db_session: Session, fake_embedder
) -> None:
    seed_skills(db_session, load_seed_file())
    headers = register_and_login(client, "empty@example.com")
    client.post("/api/v1/me/profile", json={"career_stage": "student"}, headers=headers)
    assert client.get(RECS, headers=headers).json()["semantic"]["status"] == "no_profile_text"
