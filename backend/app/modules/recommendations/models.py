from __future__ import annotations

import uuid
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import str_enum


class FeedbackVerdict(StrEnum):
    RELEVANT = "relevant"
    NOT_RELEVANT = "not_relevant"  # hides the job from the user's recommendation list


class FeedbackReason(StrEnum):
    WRONG_FIELD = "wrong_field"
    TOO_SENIOR = "too_senior"
    TOO_JUNIOR = "too_junior"
    LOCATION = "location"
    SALARY = "salary"
    SKILLS_MISMATCH = "skills_mismatch"
    OTHER = "other"


class RecommendationFeedback(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A user's verdict on one recommended job (user-owned; one per user and job).

    It personalises the list (not_relevant hides the job) and is never used to change scores.
    """

    __tablename__ = "recommendation_feedback"
    __table_args__ = (
        UniqueConstraint("user_id", "job_id"),
        CheckConstraint(
            "reason IS NULL OR verdict = 'not_relevant'", name="reason_only_when_not_relevant"
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    verdict: Mapped[FeedbackVerdict] = mapped_column(str_enum(FeedbackVerdict, "verdict"))
    reason: Mapped[FeedbackReason | None] = mapped_column(str_enum(FeedbackReason, "reason"))
