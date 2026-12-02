"""Rule-based recommendation engine (pure Python; no database, ORM or HTTP imports).

Public API:
    evaluate(candidate, job, config=DEFAULT_CONFIG) -> JobEvaluation
    rank(candidate, jobs, config=DEFAULT_CONFIG, include_ineligible=False) -> [(job, evaluation)]
"""

from app.modules.recommendations.engine.config import (
    DEFAULT_CONFIG,
    SCORING_VERSION,
    ScoringConfig,
)
from app.modules.recommendations.engine.core import evaluate, rank, score_compatibility
from app.modules.recommendations.engine.results import DISCLAIMER, JobEvaluation

__all__ = [
    "DEFAULT_CONFIG",
    "DISCLAIMER",
    "SCORING_VERSION",
    "JobEvaluation",
    "ScoringConfig",
    "evaluate",
    "rank",
    "score_compatibility",
]
