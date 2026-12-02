from __future__ import annotations

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    Computed,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import str_enum
from app.shared.embeddings.base import EMBEDDING_DIMENSION
from app.shared.enums import (
    EducationLevel,
    EmploymentType,
    JobCategory,
    JobSource,
    SeniorityLevel,
    WorkMode,
)

if TYPE_CHECKING:
    from app.modules.skills.models import Skill

# Weighted full-text document: title (A) > company (B) > description (C). Generated and stored
# by PostgreSQL itself, so it can never be out of date.
SEARCH_VECTOR_SQL = (
    "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
    "setweight(to_tsvector('english', coalesce(company_name, '')), 'B') || "
    "setweight(to_tsvector('english', coalesce(description, '')), 'C')"
)


class Job(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A job listing in the shared catalogue (reference data; only admins can change it).

    `source` distinguishes synthetic SAMPLE listings (demo data, never real openings) from
    EXTERNAL listings that link to a real posting (`external_url` is required exactly for those).
    """

    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint("min_years_experience >= 0", name="min_years_non_negative"),
        CheckConstraint("salary_min >= 0", name="salary_min_non_negative"),
        CheckConstraint("salary_min <= salary_max", name="salary_range"),
        CheckConstraint(
            "(salary_min IS NULL AND salary_max IS NULL) = (salary_currency IS NULL)",
            name="salary_has_currency",
        ),
        CheckConstraint("salary_currency ~ '^[A-Z]{3}$'", name="currency_iso"),
        CheckConstraint(
            "(source = 'external') = (external_url IS NOT NULL)", name="external_url_iff_external"
        ),
        CheckConstraint("external_url ~ '^https://'", name="external_url_https"),
        # Listing pages always filter is_active, then by one of these / sort by date.
        Index("ix_jobs_active_seniority", "is_active", "seniority"),
        Index("ix_jobs_active_category", "is_active", "category"),
        Index("ix_jobs_active_work_mode", "is_active", "work_mode"),
        Index("ix_jobs_active_created_at", "is_active", "created_at"),
        Index("ix_jobs_search_vector", "search_vector", postgresql_using="gin"),
    )

    title: Mapped[str] = mapped_column(String(200))
    company_name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[JobCategory] = mapped_column(str_enum(JobCategory, "category"))
    location: Mapped[str | None] = mapped_column(String(200))
    work_mode: Mapped[WorkMode] = mapped_column(str_enum(WorkMode, "work_mode"))
    employment_type: Mapped[EmploymentType] = mapped_column(
        str_enum(EmploymentType, "employment_type")
    )
    seniority: Mapped[SeniorityLevel] = mapped_column(str_enum(SeniorityLevel, "seniority"))
    min_years_experience: Mapped[Decimal] = mapped_column(
        Numeric(4, 1), default=Decimal("0"), server_default="0"
    )
    min_education_level: Mapped[EducationLevel | None] = mapped_column(
        str_enum(EducationLevel, "min_education_level")
    )
    salary_min: Mapped[int | None]
    salary_max: Mapped[int | None]
    salary_currency: Mapped[str | None] = mapped_column(String(3))
    source: Mapped[JobSource] = mapped_column(
        str_enum(JobSource, "source"), default=JobSource.SAMPLE, server_default="sample"
    )
    # Stable natural key for idempotent imports/seeding (e.g. "sample:backend-python-api:entry").
    source_key: Mapped[str | None] = mapped_column(String(120), unique=True)
    external_url: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed(SEARCH_VECTOR_SQL, persisted=True), deferred=True
    )

    skills: Mapped[list[JobSkill]] = relationship(
        back_populates="job", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def is_sample(self) -> bool:
        return self.source == JobSource.SAMPLE


class JobSkill(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A skill a job asks for: required or nice-to-have, with an optional minimum proficiency."""

    __tablename__ = "job_skills"
    __table_args__ = (
        UniqueConstraint("job_id", "skill_id"),
        CheckConstraint("min_proficiency BETWEEN 1 AND 5", name="min_proficiency_range"),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    skill_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("skills.id", ondelete="RESTRICT"), index=True
    )
    is_required: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    min_proficiency: Mapped[int | None] = mapped_column(SmallInteger)

    job: Mapped[Job] = relationship(back_populates="skills")
    skill: Mapped[Skill] = relationship()


class JobEmbedding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Cached semantic vector of a job's text, per model.

    `content_hash` = sha256(model + text). When the job's title, description or skills change,
    the hash no longer matches and the vector is recomputed (only for that job).
    Never exposed through the API.
    """

    __tablename__ = "job_embeddings"
    __table_args__ = (
        UniqueConstraint("job_id", "model"),
        # Approximate nearest-neighbour index for cosine distance (pgvector HNSW).
        Index(
            "ix_job_embeddings_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    model: Mapped[str] = mapped_column(String(200))
    content_hash: Mapped[str] = mapped_column(String(64))
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSION))
