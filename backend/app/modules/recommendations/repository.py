"""Database access for recommendation feedback. Every function is scoped by user_id."""

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.modules.recommendations.models import (
    FeedbackReason,
    FeedbackVerdict,
    RecommendationFeedback,
)


def feedback_by_job(db: Session, user_id: uuid.UUID) -> dict[uuid.UUID, RecommendationFeedback]:
    stmt = select(RecommendationFeedback).where(RecommendationFeedback.user_id == user_id)
    return {fb.job_id: fb for fb in db.scalars(stmt)}


def get_feedback(
    db: Session, user_id: uuid.UUID, job_id: uuid.UUID
) -> RecommendationFeedback | None:
    return db.scalar(
        select(RecommendationFeedback).where(
            RecommendationFeedback.user_id == user_id, RecommendationFeedback.job_id == job_id
        )
    )


def upsert_feedback(
    db: Session,
    user_id: uuid.UUID,
    job_id: uuid.UUID,
    verdict: FeedbackVerdict,
    reason: FeedbackReason | None,
) -> None:
    stmt = insert(RecommendationFeedback).values(
        id=uuid.uuid4(), user_id=user_id, job_id=job_id, verdict=verdict, reason=reason
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["user_id", "job_id"],
        set_={
            "verdict": stmt.excluded.verdict,
            "reason": stmt.excluded.reason,
            "updated_at": func.now(),
        },
    )
    db.execute(stmt)


def delete_feedback(db: Session, user_id: uuid.UUID, job_id: uuid.UUID) -> int:
    result = db.execute(
        delete(RecommendationFeedback).where(
            RecommendationFeedback.user_id == user_id, RecommendationFeedback.job_id == job_id
        )
    )
    return result.rowcount  # type: ignore[attr-defined]
