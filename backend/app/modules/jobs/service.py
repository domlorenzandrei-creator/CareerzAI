"""Job catalogue business logic: browsing (public), and create/update (admin only, enforced by
the router's `CurrentAdmin` dependency)."""

import logging
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, UnprocessableError
from app.modules.jobs import repository
from app.modules.jobs.models import Job, JobSkill
from app.modules.jobs.repository import JobQuery
from app.modules.jobs.sample_text import BOILERPLATE_PARAGRAPHS, RESPONSIBILITIES_HEADING
from app.modules.jobs.schemas import (
    AdminJobFilters,
    JobCreate,
    JobFilters,
    JobSkillInput,
    JobSort,
    JobUpdate,
    check_salary,
    check_source,
)
from app.modules.skills import service as skills_service
from app.shared.embeddings import Embedder, content_hash, round_similarity
from app.shared.enums import JobCategory, WorkMode
from app.shared.facts import JobFacts

logger = logging.getLogger(__name__)


def _job_not_found() -> NotFoundError:
    return NotFoundError("Job not found", code="job_not_found")


# --- browsing --------------------------------------------------------------------------------


def build_query(db: Session, filters: JobFilters) -> JobQuery:
    skill_ids = list(dict.fromkeys(skills_service.resolve_skill(db, s).id for s in filters.skills))
    sort = filters.sort or (JobSort.RELEVANCE if filters.q else JobSort.NEWEST)
    is_active = filters.is_active if isinstance(filters, AdminJobFilters) else True
    return JobQuery(
        q=filters.q,
        categories=filters.category,
        work_modes=filters.work_mode,
        employment_types=filters.employment_type,
        seniorities=filters.seniority,
        skill_ids=skill_ids,
        location=filters.location,
        company=filters.company,
        source=filters.source,
        max_years_experience=(
            float(filters.max_years_experience)
            if filters.max_years_experience is not None
            else None
        ),
        min_salary=filters.min_salary,
        currency=filters.currency,
        is_active=is_active,
        sort=sort,
        limit=filters.limit,
        offset=filters.offset,
    )


def list_jobs(db: Session, filters: JobFilters) -> tuple[list[Job], int]:
    """Public listing (active jobs only) or, for AdminJobFilters, the admin listing."""
    return repository.list_jobs(db, build_query(db, filters))


MAX_JOBS_FOR_MATCHING = 2000  # in-memory scoring; revisit (pre-filter in SQL) beyond this


def list_jobs_for_matching(
    db: Session,
    categories: list[JobCategory] | None = None,
    work_modes: list[WorkMode] | None = None,
) -> list[Job]:
    return repository.list_active_for_matching(
        db, categories or [], work_modes or [], MAX_JOBS_FOR_MATCHING
    )


def to_job_facts(job: Job) -> JobFacts:
    """ORM → plain engine input. The engine never sees the Job model."""
    required = {js.skill.slug: js.min_proficiency for js in job.skills if js.is_required}
    nice = {js.skill.slug: js.min_proficiency for js in job.skills if not js.is_required}
    return JobFacts(
        id=job.id,
        title=job.title,
        category=job.category,
        seniority=job.seniority,
        employment_type=job.employment_type,
        work_mode=job.work_mode,
        location=job.location,
        min_years_experience=float(job.min_years_experience),
        min_education_level=job.min_education_level,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        salary_currency=job.salary_currency,
        required_skills=required,
        nice_to_have_skills=nice,
        skill_names={js.skill.slug: js.skill.name for js in job.skills},
        text=f"{job.title}\n{job.description}",
    )


# --- semantic embeddings ---------------------------------------------------------------------

_CATEGORY_TEXT = {
    JobCategory.BACKEND: "backend software development",
    JobCategory.FRONTEND: "frontend web development",
    JobCategory.FULLSTACK: "full-stack web development",
    JobCategory.DATA: "data analysis and data engineering",
    JobCategory.AI_ML: "artificial intelligence and machine learning",
    JobCategory.CYBERSECURITY: "cybersecurity",
    JobCategory.CLOUD_DEVOPS: "cloud infrastructure and DevOps",
    JobCategory.IT_SUPPORT: "IT support and systems administration",
    JobCategory.OTHER: "general",
}
DESCRIPTION_CHARS = 700  # the model reads ~256 tokens; put the most informative text first


def _distinctive_description(description: str) -> str:
    """Drop paragraphs/headings shared by many listings (sample footer, seniority blurbs):
    identical boilerplate makes unrelated jobs look similar to the model."""
    paragraphs = [p.strip() for p in description.split("\n\n")]
    kept = [p for p in paragraphs if p and p not in BOILERPLATE_PARAGRAPHS]
    return "\n".join(kept).replace(RESPONSIBILITIES_HEADING, "").strip()


def job_embedding_text(job: Job) -> str:
    """What the model 'reads' for a job: title, field, skills, then the distinctive start of the
    description. Changing any of these changes the content hash → re-embedding."""
    required = sorted(js.skill.name for js in job.skills if js.is_required)
    nice = sorted(js.skill.name for js in job.skills if not js.is_required)
    parts = [
        f"Job title: {job.title}.",
        f"Field: {_CATEGORY_TEXT[job.category]}.",
        f"Required skills: {', '.join(required)}." if required else "",
        f"Nice-to-have skills: {', '.join(nice)}." if nice else "",
        _distinctive_description(job.description)[:DESCRIPTION_CHARS],
    ]
    return " ".join(p for p in parts if p)


def refresh_job_embeddings(
    db: Session, jobs: list[Job], embedder: Embedder, *, force: bool = False
) -> int:
    """Embed jobs whose vector is missing or stale (content changed); reuse the rest.

    Returns how many were (re)computed. Raises EmbeddingUnavailableError if the model isn't
    ready. Logs counts only, never job text.
    """
    texts = {job.id: job_embedding_text(job) for job in jobs}
    digests = {job_id: content_hash(embedder.model_name, text) for job_id, text in texts.items()}
    stored = {} if force else repository.embedding_hashes(db, list(texts), embedder.model_name)
    stale = sorted((jid for jid in texts if stored.get(jid) != digests[jid]), key=str)
    if not stale:
        return 0
    vectors = embedder.embed([texts[jid] for jid in stale])
    repository.upsert_embeddings(
        db,
        embedder.model_name,
        [(jid, digests[jid], vector) for jid, vector in zip(stale, vectors, strict=True)],
    )
    db.commit()
    logger.info("Embedded %d job(s) with %s", len(stale), embedder.model_name)
    return len(stale)


def job_similarities(
    db: Session, job_ids: list[uuid.UUID], model: str, vector: list[float]
) -> dict[uuid.UUID, float]:
    return {
        job_id: round_similarity(sim)
        for job_id, sim in repository.cosine_similarities(db, job_ids, model, vector).items()
    }


def list_all_jobs(db: Session) -> list[Job]:
    return repository.list_all_with_skills(db)


def get_job(db: Session, job_id: uuid.UUID, *, include_inactive: bool = False) -> Job:
    job = repository.get(db, job_id, include_inactive=include_inactive)
    if job is None:
        raise _job_not_found()
    return job


def get_jobs_by_ids(db: Session, job_ids: list[uuid.UUID]) -> dict[uuid.UUID, Job]:
    """Active and inactive jobs by id (e.g. for a user's saved jobs, which may be unpublished)."""
    return {job.id: job for job in repository.get_many(db, job_ids)}


# --- admin writes ----------------------------------------------------------------------------


def _resolve_skills(db: Session, items: list[JobSkillInput], *, required: bool) -> list[JobSkill]:
    entries = []
    for item in items:
        skill = skills_service.resolve_skill(db, item.skill)
        entries.append(
            JobSkill(
                skill_id=skill.id,
                skill=skill,
                is_required=required,
                min_proficiency=item.min_proficiency,
            )
        )
    return entries


def _ensure_distinct(entries: list[JobSkill]) -> None:
    seen: set[uuid.UUID] = set()
    for entry in entries:
        if entry.skill_id in seen:
            raise UnprocessableError(
                f"'{entry.skill.name}' is listed more than once (aliases count as the same skill)",
                code="duplicate_skill",
            )
        seen.add(entry.skill_id)


def build_job(db: Session, data: JobCreate) -> Job:
    """Validate + resolve into an unsaved Job (shared by create_job and seeding)."""
    entries = _resolve_skills(db, data.required_skills, required=True) + _resolve_skills(
        db, data.nice_to_have_skills, required=False
    )
    _ensure_distinct(entries)
    job = Job(**data.model_dump(exclude={"required_skills", "nice_to_have_skills"}))
    job.skills = entries
    return job


def create_job(db: Session, data: JobCreate) -> Job:
    if data.source_key and repository.source_key_taken(db, data.source_key):
        raise ConflictError("source_key is already used by another job", code="source_key_taken")
    job = build_job(db, data)
    db.add(job)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Job conflicts with an existing job", code="conflict") from exc
    return get_job(db, job.id, include_inactive=True)


def update_job(db: Session, job_id: uuid.UUID, data: JobUpdate) -> Job:
    job = get_job(db, job_id, include_inactive=True)
    for name, value in data.scalar_changes().items():
        setattr(job, name, value)
    # Validate the merged state (a PATCH may change one half of a related pair).
    try:
        check_salary(job.salary_min, job.salary_max, job.salary_currency)
        check_source(job.source, job.external_url)
    except ValueError as exc:
        db.rollback()
        raise UnprocessableError(str(exc), code="invalid_job") from exc

    if data.required_skills is not None or data.nice_to_have_skills is not None:
        try:
            _replace_skills(db, job, data)
        except UnprocessableError:
            db.rollback()
            raise
    db.commit()
    return get_job(db, job_id, include_inactive=True)


def _replace_skills(db: Session, job: Job, data: JobUpdate) -> None:
    keep_required = data.required_skills is None
    keep_nice = data.nice_to_have_skills is None
    kept = [
        js
        for js in job.skills
        if (js.is_required and keep_required) or (not js.is_required and keep_nice)
    ]
    new = []
    if data.required_skills is not None:
        new += _resolve_skills(db, data.required_skills, required=True)
    if data.nice_to_have_skills is not None:
        new += _resolve_skills(db, data.nice_to_have_skills, required=False)
    _ensure_distinct(kept + new)

    job.skills = kept
    db.flush()  # delete replaced rows first, so re-adding a skill can't hit the unique constraint
    job.skills.extend(new)
