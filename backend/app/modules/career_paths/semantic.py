"""Semantic signal for career fit: similarity between the caller's profile and each career.

Like recommendations/semantic.py, this lives outside the pure engine and degrades to rules-only
scoring (with a status) whenever the model isn't ready. Role vectors aren't stored in the
database: 15 short texts are embedded once per process and model, then reused from memory. The
profile vector is the caller's own stored one (profiles.service), shared with job matching.
"""

import logging
import math
import threading
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy.orm import Session

from app.modules.career_paths.catalog import CareerRoleEntry, get_catalog
from app.modules.profiles import service as profiles_service
from app.shared.embeddings import (
    Embedder,
    EmbeddingUnavailableError,
    content_hash,
    get_embedder,
    round_similarity,
)

logger = logging.getLogger(__name__)

SemanticState = Literal["available", "warming_up", "unavailable", "disabled", "no_profile_text"]

_DETAILS: dict[SemanticState, str] = {
    "available": "Semantic similarity is included in career-fit scores.",
    "warming_up": "The local language model is still loading; career fit uses the rule-based "
    "components only for now.",
    "unavailable": "The local language model isn't available; career fit uses the rule-based "
    "components only.",
    "disabled": "Semantic matching is turned off; career fit uses the rule-based components only.",
    "no_profile_text": "Add target roles, skills or a summary to your profile to enable "
    "semantic matching.",
}

_role_vectors: dict[str, list[float]] = {}  # content hash -> vector
_lock = threading.Lock()


@dataclass(frozen=True)
class CareerSemanticResult:
    status: SemanticState
    model: str | None = None
    similarities: dict[str, float] | None = field(default=None)

    @property
    def detail(self) -> str:
        return _DETAILS[self.status]


def role_embedding_text(role: CareerRoleEntry, skill_names: Mapping[str, str]) -> str:
    """What the model 'reads' for a career: what it is, what the work involves, its skills."""

    def names(slugs: list[str]) -> str:
        return ", ".join(skill_names.get(s, s) for s in slugs)

    core = [s for c in role.core_skills for s in (c.skill, *c.alternatives)]
    parts = [
        f"{role.name}.",
        f"Also known as: {', '.join(role.aliases)}." if role.aliases else "",
        role.summary,
        f"Responsibilities: {'; '.join(role.responsibilities)}.",
        f"Core skills: {names(core)}.",
        f"Supporting skills: {names(role.recommended_skills)}." if role.recommended_skills else "",
    ]
    return " ".join(p for p in parts if p)


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def _role_vectors_for(embedder: Embedder, texts: dict[str, str]) -> dict[str, list[float]]:
    keys = {slug: content_hash(embedder.model_name, text) for slug, text in texts.items()}
    with _lock:
        missing = [slug for slug, key in keys.items() if key not in _role_vectors]
    if missing:
        vectors = embedder.embed([texts[slug] for slug in missing])
        with _lock:
            for slug, vector in zip(missing, vectors, strict=True):
                _role_vectors[keys[slug]] = vector
    with _lock:
        return {slug: _role_vectors[key] for slug, key in keys.items()}


def clear_cache() -> None:
    with _lock:
        _role_vectors.clear()


def compute(
    db: Session, user_id: uuid.UUID, skill_names: Mapping[str, str]
) -> CareerSemanticResult:
    embedder = get_embedder()
    if embedder is None:
        return CareerSemanticResult("disabled")
    status = embedder.status()
    if status in ("not_loaded", "loading"):
        embedder.start_loading()
        return CareerSemanticResult("warming_up", embedder.model_name)
    if status != "ready":
        return CareerSemanticResult("unavailable", embedder.model_name)
    try:
        profile_vector = profiles_service.get_profile_embedding(db, user_id, embedder)
        if profile_vector is None:
            return CareerSemanticResult("no_profile_text", embedder.model_name)
        texts = {r.slug: role_embedding_text(r, skill_names) for r in get_catalog().roles}
        role_vectors = _role_vectors_for(embedder, texts)
    except EmbeddingUnavailableError:
        logger.warning("Career semantic matching skipped: embedding model became unavailable")
        return CareerSemanticResult("unavailable", embedder.model_name)
    similarities = {
        slug: round_similarity(_cosine(profile_vector, vector))
        for slug, vector in role_vectors.items()
    }
    return CareerSemanticResult("available", embedder.model_name, similarities)
