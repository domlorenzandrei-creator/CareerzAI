"""Database access for the job catalogue (shared reference data, not user-owned)."""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import Select, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, selectinload

from app.modules.jobs.models import Job, JobEmbedding, JobSkill
from app.modules.jobs.schemas import JobSort
from app.shared.enums import EmploymentType, JobCategory, JobSource, SeniorityLevel, WorkMode


@dataclass
class JobQuery:
    """Resolved, validated listing criteria (skill filters are already skill ids)."""

    q: str | None = None
    categories: list[JobCategory] = field(default_factory=list)
    work_modes: list[WorkMode] = field(default_factory=list)
    employment_types: list[EmploymentType] = field(default_factory=list)
    seniorities: list[SeniorityLevel] = field(default_factory=list)
    skill_ids: list[uuid.UUID] = field(default_factory=list)
    location: str | None = None
    company: str | None = None
    source: JobSource | None = None
    max_years_experience: float | None = None
    min_salary: int | None = None
    currency: str | None = None
    is_active: bool | None = True  # None = both (admin only)
    sort: JobSort = JobSort.NEWEST
    limit: int = 20
    offset: int = 0


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _with_skills(stmt: Select) -> Select:
    return stmt.options(selectinload(Job.skills).joinedload(JobSkill.skill))


def list_jobs(db: Session, query: JobQuery) -> tuple[list[Job], int]:
    stmt = select(Job)
    tsquery = func.websearch_to_tsquery("english", query.q) if query.q else None

    if query.is_active is not None:
        stmt = stmt.where(Job.is_active.is_(query.is_active))
    if tsquery is not None:
        # websearch_to_tsquery accepts arbitrary user text safely (quotes, OR, -exclusions).
        stmt = stmt.where(Job.search_vector.op("@@")(tsquery))
    if query.categories:
        stmt = stmt.where(Job.category.in_(query.categories))
    if query.work_modes:
        stmt = stmt.where(Job.work_mode.in_(query.work_modes))
    if query.employment_types:
        stmt = stmt.where(Job.employment_type.in_(query.employment_types))
    if query.seniorities:
        stmt = stmt.where(Job.seniority.in_(query.seniorities))
    for skill_id in query.skill_ids:  # ALL listed skills (each narrows the result)
        stmt = stmt.where(Job.id.in_(select(JobSkill.job_id).where(JobSkill.skill_id == skill_id)))
    if query.location:
        stmt = stmt.where(Job.location.ilike(f"%{_escape_like(query.location)}%", escape="\\"))
    if query.company:
        stmt = stmt.where(Job.company_name.ilike(f"%{_escape_like(query.company)}%", escape="\\"))
    if query.source is not None:
        stmt = stmt.where(Job.source == query.source)
    if query.max_years_experience is not None:
        stmt = stmt.where(Job.min_years_experience <= query.max_years_experience)
    if query.min_salary is not None:
        # "Pays at least X": the top of the range (or the minimum, if no top) reaches X.
        stmt = stmt.where(
            Job.salary_currency == query.currency,
            func.coalesce(Job.salary_max, Job.salary_min) >= query.min_salary,
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    order = {
        JobSort.NEWEST: [Job.created_at.desc()],
        JobSort.OLDEST: [Job.created_at.asc()],
        JobSort.TITLE: [Job.title.asc()],
        JobSort.SALARY_HIGH: [Job.salary_max.desc().nulls_last()],
        JobSort.SALARY_LOW: [Job.salary_min.asc().nulls_last()],
        JobSort.RELEVANCE: (
            [func.ts_rank_cd(Job.search_vector, tsquery).desc(), Job.created_at.desc()]
            if tsquery is not None
            else [Job.created_at.desc()]
        ),
    }[query.sort]
    stmt = stmt.order_by(*order, Job.id).limit(query.limit).offset(query.offset)
    return list(db.scalars(_with_skills(stmt))), total


def list_active_for_matching(
    db: Session,
    categories: list[JobCategory],
    work_modes: list[WorkMode],
    limit: int,
) -> list[Job]:
    """All active jobs (optionally narrowed), with skills, for the recommendation engine."""
    stmt = select(Job).where(Job.is_active.is_(True))
    if categories:
        stmt = stmt.where(Job.category.in_(categories))
    if work_modes:
        stmt = stmt.where(Job.work_mode.in_(work_modes))
    stmt = stmt.order_by(Job.created_at.desc(), Job.id).limit(limit)
    return list(db.scalars(_with_skills(stmt)))


def list_all_with_skills(db: Session) -> list[Job]:
    return list(db.scalars(_with_skills(select(Job).order_by(Job.created_at, Job.id))))


# --- embeddings ------------------------------------------------------------------------------


def embedding_hashes(db: Session, job_ids: list[uuid.UUID], model: str) -> dict[uuid.UUID, str]:
    if not job_ids:
        return {}
    stmt = select(JobEmbedding.job_id, JobEmbedding.content_hash).where(
        JobEmbedding.model == model, JobEmbedding.job_id.in_(job_ids)
    )
    return {row.job_id: row.content_hash for row in db.execute(stmt)}


def upsert_embeddings(
    db: Session, model: str, rows: list[tuple[uuid.UUID, str, list[float]]]
) -> None:
    """Insert or replace (job_id, model) vectors in one statement (safe under concurrency)."""
    if not rows:
        return
    stmt = pg_insert(JobEmbedding).values(
        [
            {"job_id": job_id, "model": model, "content_hash": digest, "embedding": vector}
            for job_id, digest, vector in rows
        ]
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["job_id", "model"],
        set_={
            "content_hash": stmt.excluded.content_hash,
            "embedding": stmt.excluded.embedding,
            "updated_at": func.now(),
        },
    )
    db.execute(stmt)


def cosine_similarities(
    db: Session, job_ids: list[uuid.UUID], model: str, vector: list[float]
) -> dict[uuid.UUID, float]:
    """Cosine similarity computed inside PostgreSQL (pgvector `<=>` is cosine distance)."""
    if not job_ids:
        return {}
    distance = JobEmbedding.embedding.cosine_distance(vector)
    stmt = select(JobEmbedding.job_id, (1 - distance).label("similarity")).where(
        JobEmbedding.model == model, JobEmbedding.job_id.in_(job_ids)
    )
    return {row.job_id: float(row.similarity) for row in db.execute(stmt)}


def get(db: Session, job_id: uuid.UUID, *, include_inactive: bool) -> Job | None:
    stmt = select(Job).where(Job.id == job_id).execution_options(populate_existing=True)
    if not include_inactive:
        stmt = stmt.where(Job.is_active.is_(True))
    return db.scalar(_with_skills(stmt))


def get_by_source_key(db: Session, source_key: str) -> Job | None:
    return db.scalar(_with_skills(select(Job).where(Job.source_key == source_key)))


def source_key_taken(db: Session, source_key: str, exclude_id: uuid.UUID | None = None) -> bool:
    stmt = select(Job.id).where(Job.source_key == source_key)
    if exclude_id is not None:
        stmt = stmt.where(Job.id != exclude_id)
    return db.scalar(stmt) is not None


def get_many(db: Session, job_ids: list[uuid.UUID]) -> list[Job]:
    """Jobs by id (active or not), with skills. Order is not guaranteed."""
    if not job_ids:
        return []
    return list(db.scalars(_with_skills(select(Job).where(Job.id.in_(job_ids)))))
