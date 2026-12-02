from __future__ import annotations

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    ForeignKey,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import str_enum
from app.shared.embeddings.base import EMBEDDING_DIMENSION
from app.shared.enums import CareerStage, EducationLevel, WorkMode

if TYPE_CHECKING:
    from app.modules.skills.models import Skill
    from app.modules.users.models import User

MAX_TARGET_ROLES = 10
MAX_SKILLS_PER_PROFILE = 100


class CandidateProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A user's career profile: the input to matching. Exactly one per user (user-owned data)."""

    __tablename__ = "candidate_profiles"
    __table_args__ = (
        CheckConstraint("years_experience >= 0 AND years_experience <= 60", name="years_range"),
        CheckConstraint("desired_salary_min >= 0", name="salary_non_negative"),
        CheckConstraint(
            "(desired_salary_min IS NULL) = (salary_currency IS NULL)",
            name="salary_has_currency",
        ),
        CheckConstraint("salary_currency ~ '^[A-Z]{3}$'", name="currency_iso"),
        CheckConstraint(
            f"cardinality(target_roles) <= {MAX_TARGET_ROLES}", name="target_roles_max"
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    career_stage: Mapped[CareerStage] = mapped_column(str_enum(CareerStage, "career_stage"))
    headline: Mapped[str | None] = mapped_column(String(200))
    summary: Mapped[str | None] = mapped_column(Text)
    current_title: Mapped[str | None] = mapped_column(String(200))
    # Free-text role names for now (e.g. "Backend Engineer"); M8 maps them onto career roles.
    target_roles: Mapped[list[str]] = mapped_column(
        ARRAY(String(100)), default=list, server_default=text("'{}'")
    )
    years_experience: Mapped[Decimal] = mapped_column(
        Numeric(4, 1), default=Decimal("0"), server_default="0"
    )
    education_level: Mapped[EducationLevel | None] = mapped_column(
        str_enum(EducationLevel, "education_level")
    )
    field_of_study: Mapped[str | None] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(200))
    preferred_work_mode: Mapped[WorkMode | None] = mapped_column(
        str_enum(WorkMode, "preferred_work_mode")
    )  # NULL = no preference
    desired_salary_min: Mapped[int | None]
    salary_currency: Mapped[str | None] = mapped_column(String(3))

    user: Mapped[User] = relationship(back_populates="profile")
    skills: Mapped[list[ProfileSkill]] = relationship(
        back_populates="profile", cascade="all, delete-orphan", passive_deletes=True
    )


class ProfileSkill(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A skill a candidate has, with self-rated proficiency (1 = beginner … 5 = expert)."""

    __tablename__ = "profile_skills"
    __table_args__ = (
        UniqueConstraint("profile_id", "skill_id"),
        CheckConstraint("proficiency BETWEEN 1 AND 5", name="proficiency_range"),
        CheckConstraint("years_used >= 0", name="years_used_non_negative"),
    )

    # The (profile_id, skill_id) unique constraint also serves as the index for profile_id.
    profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE")
    )
    # RESTRICT: a skill still in use can't be deleted silently from the taxonomy.
    skill_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("skills.id", ondelete="RESTRICT"), index=True
    )
    proficiency: Mapped[int] = mapped_column(SmallInteger, default=3, server_default="3")
    years_used: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))

    profile: Mapped[CandidateProfile] = relationship(back_populates="skills")
    skill: Mapped[Skill] = relationship()


class ProfileEmbedding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Cached semantic vector of a candidate's profile text (user-owned, via the profile).

    Deleted with the profile (and therefore with the user, including expired guests).
    Only ever read for the authenticated owner's own recommendations. Never exposed via the API.
    """

    __tablename__ = "profile_embeddings"
    __table_args__ = (UniqueConstraint("profile_id", "model"),)

    profile_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE")
    )
    model: Mapped[str] = mapped_column(String(200))
    content_hash: Mapped[str] = mapped_column(String(64))
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSION))
