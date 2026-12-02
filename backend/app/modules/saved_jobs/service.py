"""Saved (bookmarked) jobs. Only ever reads or changes the caller's own rows."""

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, UnprocessableError
from app.modules.jobs import service as jobs_service
from app.modules.jobs.schemas import SAMPLE_NOTICE, JobSummary
from app.modules.saved_jobs import repository
from app.modules.saved_jobs.models import MAX_SAVED_JOBS, SavedJob
from app.modules.saved_jobs.schemas import SavedJobPage, SavedJobRead


def _read(entry: SavedJob, job) -> SavedJobRead:
    return SavedJobRead(
        job=JobSummary.from_job(job), saved_at=entry.created_at, available=job.is_active
    )


def list_saved(db: Session, user_id: uuid.UUID, limit: int, offset: int) -> SavedJobPage:
    entries = repository.list_page(db, user_id, limit, offset)
    jobs = jobs_service.get_jobs_by_ids(db, [e.job_id for e in entries])
    items = [_read(e, jobs[e.job_id]) for e in entries if e.job_id in jobs]
    return SavedJobPage(
        items=items,
        total=repository.count(db, user_id),
        limit=limit,
        offset=offset,
        notice=SAMPLE_NOTICE if any(i.job.is_sample for i in items) else None,
    )


def save(db: Session, user_id: uuid.UUID, job_id: uuid.UUID) -> tuple[SavedJobRead, bool]:
    """Bookmark an active job. Idempotent: saving twice returns the existing entry."""
    job = jobs_service.get_job(db, job_id)  # active listings only; 404 otherwise
    entry = repository.get(db, user_id, job_id)
    if entry is not None:
        return _read(entry, job), False
    if repository.count(db, user_id) >= MAX_SAVED_JOBS:
        raise UnprocessableError(
            f"You can save at most {MAX_SAVED_JOBS} jobs", code="too_many_saved_jobs"
        )
    entry = SavedJob(user_id=user_id, job_id=job_id)
    db.add(entry)
    try:
        db.commit()
    except IntegrityError:  # saved concurrently by another request of the same user
        db.rollback()
        entry = repository.get(db, user_id, job_id)
        assert entry is not None
        return _read(entry, job), False
    db.refresh(entry)
    return _read(entry, job), True


def unsave(db: Session, user_id: uuid.UUID, job_id: uuid.UUID) -> None:
    if repository.remove(db, user_id, job_id) == 0:
        raise NotFoundError("This job isn't in your saved jobs", code="saved_job_not_found")
    db.commit()


def saved_job_ids(db: Session, user_id: uuid.UUID, job_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    return repository.saved_ids(db, user_id, job_ids)
