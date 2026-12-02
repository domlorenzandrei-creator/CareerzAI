"""Embedding infrastructure without a real model: lazy loading, failures, provider, hashing."""

import os
import threading
import uuid
from datetime import UTC, datetime

import pytest

from app.modules.jobs.models import Job, JobSkill
from app.modules.jobs.sample_text import SAMPLE_FOOTER, SENIORITY_TEXT
from app.modules.jobs.service import job_embedding_text
from app.modules.profiles.models import CandidateProfile, ProfileSkill
from app.modules.profiles.service import candidate_embedding_text
from app.modules.skills.models import Skill
from app.shared.embeddings import (
    EMBEDDING_DIMENSION,
    EmbeddingUnavailableError,
    content_hash,
    get_embedder,
    override_embedder,
    provider,
    round_similarity,
)
from app.shared.embeddings.sentence_transformer import SentenceTransformerEmbedder
from app.shared.enums import JobCategory, SeniorityLevel
from tests.fakes import FakeEmbedder, cosine


class FakeModel:
    def __init__(self, dimension: int = EMBEDDING_DIMENSION) -> None:
        self.dimension = dimension
        self.encoded: list[list[str]] = []

    def get_embedding_dimension(self) -> int:
        return self.dimension

    def encode(self, texts, **kwargs):
        assert kwargs["normalize_embeddings"] is True
        self.encoded.append(list(texts))
        return [[1.0] + [0.0] * (self.dimension - 1) for _ in texts]


# --- hashing & rounding ----------------------------------------------------------------------


def test_content_hash_depends_on_model_and_text() -> None:
    h = content_hash("model-a", "Backend engineer")
    assert h == content_hash("model-a", "Backend engineer")
    assert h != content_hash("model-b", "Backend engineer")
    assert h != content_hash("model-a", "Backend engineer.")
    assert len(h) == 64


def test_round_similarity_absorbs_float_noise() -> None:
    assert round_similarity(0.7123456) == round_similarity(0.7123457) == 0.7123


# --- lazy, non-blocking loading --------------------------------------------------------------


def test_loads_lazily_and_only_once() -> None:
    calls = []

    def loader(name: str, allow_download: bool) -> FakeModel:
        calls.append((name, allow_download))
        return FakeModel()

    embedder = SentenceTransformerEmbedder("some/model", loader=loader)
    assert embedder.status() == "not_loaded"
    assert calls == []  # constructing it loads nothing
    with pytest.raises(EmbeddingUnavailableError):
        embedder.embed(["x"])
    assert embedder.wait_until_ready(5)
    embedder.start_loading()
    assert calls == [("some/model", False)]  # offline by default, loaded once
    assert embedder.embed(["a", "b"]) == [[1.0] + [0.0] * 383] * 2
    assert embedder.embed([]) == []


def test_start_loading_never_blocks_the_caller() -> None:
    release = threading.Event()

    def slow_loader(name: str, allow_download: bool) -> FakeModel:
        release.wait(5)
        return FakeModel()

    embedder = SentenceTransformerEmbedder("slow/model", loader=slow_loader)
    embedder.start_loading()  # returns immediately although the loader is still waiting
    assert embedder.status() == "loading"
    with pytest.raises(EmbeddingUnavailableError):
        embedder.embed(["x"])
    release.set()
    assert embedder.wait_until_ready(5)


def test_load_failure_means_unavailable_not_crash(caplog) -> None:
    def broken_loader(name: str, allow_download: bool):
        raise OSError("model files not found in cache (private detail)")

    embedder = SentenceTransformerEmbedder("missing/model", loader=broken_loader)
    assert embedder.wait_until_ready(5) is False
    assert embedder.status() == "unavailable"
    with pytest.raises(EmbeddingUnavailableError):
        embedder.embed(["x"])
    assert "OSError" in caplog.text
    assert "private detail" not in caplog.text  # only the error type is logged


def test_wrong_dimension_model_is_rejected() -> None:
    embedder = SentenceTransformerEmbedder("big/model", loader=lambda n, d: FakeModel(768))
    assert embedder.wait_until_ready(5) is False
    assert embedder.status() == "unavailable"


def test_real_loader_respects_offline_mode_for_unknown_model() -> None:
    """With downloads disallowed, a model that isn't cached fails fast (no network access)."""
    embedder = SentenceTransformerEmbedder("careermatch-test/does-not-exist", allow_download=False)
    assert embedder.wait_until_ready(120) is False
    assert os.environ.get("HF_HUB_OFFLINE") == "1"


# --- provider --------------------------------------------------------------------------------


def test_provider_override_and_disabled_setting(monkeypatch) -> None:
    fake = FakeEmbedder()
    override_embedder(fake)
    assert get_embedder() is fake
    override_embedder(None)
    assert get_embedder() is None

    provider.clear_embedder_override()
    settings = provider.get_settings().model_copy(update={"semantic_matching_enabled": False})
    monkeypatch.setattr(provider, "get_settings", lambda: settings)
    assert get_embedder() is None


def test_provider_builds_a_lazy_embedder_from_settings(monkeypatch) -> None:
    provider.clear_embedder_override()
    settings = provider.get_settings().model_copy(
        update={"semantic_matching_enabled": True, "embedding_model": "configured/model"}
    )
    monkeypatch.setattr(provider, "get_settings", lambda: settings)
    monkeypatch.setattr(provider, "_default", None)
    embedder = get_embedder()
    assert embedder.model_name == "configured/model"
    assert embedder.status() == "not_loaded"  # building it doesn't load the model
    assert get_embedder() is embedder


# --- fake embedder sanity --------------------------------------------------------------------


def test_fake_embedder_related_beats_unrelated_and_is_deterministic() -> None:
    v = FakeEmbedder.vector
    base = v("Backend developer building Python APIs with Postgres")
    related = v("Python backend engineer: REST API services on PostgreSQL")
    unrelated = v("Pastry chef baking sourdough bread")
    assert cosine(base, related) > cosine(base, unrelated)
    assert v("same text") == v("same text")
    assert abs(cosine(base, base) - 1.0) < 1e-9


# --- text representations --------------------------------------------------------------------


def _skill(name: str) -> Skill:
    return Skill(id=uuid.uuid4(), name=name, slug=name.lower())


def test_job_text_has_title_field_skills_and_no_boilerplate() -> None:
    job = Job(
        title="Data Engineer",
        category=JobCategory.DATA,
        description=(
            "Build pipelines for an energy company.\n\nWhat you'll do:\n- Model warehouse tables"
            f"\n\n{SENIORITY_TEXT[SeniorityLevel.MID]}\n\n{SAMPLE_FOOTER}"
        ),
        skills=[
            JobSkill(skill=_skill("Python"), is_required=True),
            JobSkill(skill=_skill("AWS"), is_required=False),
        ],
    )
    text = job_embedding_text(job)
    assert text.startswith("Job title: Data Engineer. Field: data analysis and data engineering.")
    assert "Required skills: Python." in text and "Nice-to-have skills: AWS." in text
    assert "Build pipelines" in text and "Model warehouse tables" in text
    assert SAMPLE_FOOTER not in text
    assert SENIORITY_TEXT[SeniorityLevel.MID] not in text
    assert "What you'll do" not in text


def test_job_text_is_bounded() -> None:
    job = Job(title="T", category=JobCategory.OTHER, description="word " * 5000, skills=[])
    assert len(job_embedding_text(job)) < 800


def test_candidate_text_includes_direction_and_skills_but_not_personal_logistics() -> None:
    profile = CandidateProfile(
        target_roles=["Backend Engineer"],
        current_title="Math Teacher",
        field_of_study="Mathematics",
        summary="Built small web APIs.",
        headline=None,
        location="Manila",
        desired_salary_min=50000,
        skills=[ProfileSkill(skill=_skill("Python"), proficiency=4)],
    )
    text = candidate_embedding_text(profile)
    assert "Target roles: Backend Engineer." in text
    assert "Skills: Python (advanced)." in text
    assert "Math Teacher" in text and "Built small web APIs." in text
    assert "Manila" not in text and "50000" not in text


def test_empty_profile_has_no_text_to_embed() -> None:
    profile = CandidateProfile(target_roles=[], skills=[], created_at=datetime.now(UTC))
    assert candidate_embedding_text(profile) == ""
