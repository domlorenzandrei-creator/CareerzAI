"""Semantic signals for the engine: cosine similarity between the caller's profile and jobs.

Lives OUTSIDE the pure engine: it touches the model and the database, then hands the engine
plain numbers (`{job_id: {"semantic_similarity": 0.63}}`).

Never blocks a request on model loading and never fails a request because of the model: every
problem degrades to rules-only scoring with a clear status.
"""

import logging
import uuid
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy.orm import Session

from app.modules.jobs import service as jobs_service
from app.modules.jobs.models import Job
from app.modules.profiles import service as profiles_service
from app.shared.embeddings import EmbeddingUnavailableError, get_embedder

logger = logging.getLogger(__name__)

SemanticState = Literal["available", "warming_up", "unavailable", "disabled", "no_profile_text"]

_DETAILS: dict[SemanticState, str] = {
    "available": "Semantic similarity is included in compatibility scores.",
    "warming_up": "The local language model is still loading; scores use the rule-based "
    "components only for now.",
    "unavailable": "The local language model isn't available; scores use the rule-based "
    "components only.",
    "disabled": "Semantic matching is turned off; scores use the rule-based components only.",
    "no_profile_text": "Add target roles, skills or a summary to your profile to enable "
    "semantic matching.",
}


@dataclass(frozen=True)
class SemanticResult:
    status: SemanticState
    model: str | None = None
    similarities: dict[uuid.UUID, float] = field(default_factory=dict)

    @property
    def detail(self) -> str:
        return _DETAILS[self.status]

    def signals(self) -> dict[uuid.UUID, dict[str, float]]:
        return {jid: {"semantic_similarity": sim} for jid, sim in self.similarities.items()}


def compute(db: Session, user_id: uuid.UUID, jobs: list[Job]) -> SemanticResult:
    """Similarities between the caller's own profile and `jobs`.

    Reuses stored vectors; embeds only the profile/jobs whose text changed or was never embedded.
    """
    embedder = get_embedder()
    if embedder is None:
        return SemanticResult("disabled")
    status = embedder.status()
    if status in ("not_loaded", "loading"):
        embedder.start_loading()  # no-op if already loading; returns immediately
        return SemanticResult("warming_up", embedder.model_name)
    if status != "ready":
        return SemanticResult("unavailable", embedder.model_name)

    try:
        vector = profiles_service.get_profile_embedding(db, user_id, embedder)
        if vector is None:
            return SemanticResult("no_profile_text", embedder.model_name)
        jobs_service.refresh_job_embeddings(db, jobs, embedder)
    except EmbeddingUnavailableError:
        logger.warning("Semantic matching skipped: embedding model became unavailable")
        return SemanticResult("unavailable", embedder.model_name)

    similarities = jobs_service.job_similarities(
        db, [job.id for job in jobs], embedder.model_name, vector
    )
    return SemanticResult("available", embedder.model_name, similarities)
