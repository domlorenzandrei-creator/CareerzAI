"""Resume workflow: upload/replace → extract → review suggestions → apply approved data → delete.

Every function takes the caller's user_id (from the verified token). Logs contain ids, formats,
sizes and status codes only, never filenames, extracted text or personal details.
"""

import logging
import uuid
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.modules.profiles import service as profiles_service
from app.modules.resumes import repository
from app.modules.resumes.files import extract_text, validate_upload
from app.modules.resumes.models import ExtractionStatus, Resume
from app.modules.resumes.parser import VocabularyTerm, parse_resume
from app.modules.resumes.schemas import ResumeApplyRequest
from app.modules.resumes.storage import get_resume_storage
from app.modules.skills import service as skills_service

logger = logging.getLogger(__name__)

ORPHAN_GRACE_SECONDS = 3600  # never sweep files young enough to belong to an in-flight upload


def _not_found() -> NotFoundError:
    return NotFoundError("You haven't uploaded a resume yet.", code="resume_not_found")


def get_resume(db: Session, user_id: uuid.UUID) -> Resume:
    resume = repository.get_by_user(db, user_id)
    if resume is None:
        raise _not_found()
    return resume


def upload_resume(
    db: Session,
    user_id: uuid.UUID,
    *,
    filename: str | None,
    content_type: str | None,
    data: bytes,
    today: date | None = None,
) -> tuple[Resume, bool]:
    """Validate, extract, store, and upsert the caller's resume. Returns (resume, replaced)."""
    settings = get_settings()
    file = validate_upload(
        filename,
        content_type,
        data,
        max_bytes=settings.resume_max_bytes,
        max_pages=settings.resume_max_pdf_pages,
    )
    extracted = extract_text(file)
    suggestions = None
    if extracted.status is ExtractionStatus.SUCCEEDED:
        vocab = [VocabularyTerm(*entry) for entry in skills_service.vocabulary(db)]
        suggestions = parse_resume(extracted.text, vocab, today or datetime.now(UTC).date())

    storage = get_resume_storage()
    new_key = storage.save(file.data, file.file_format.value)
    old_key = None
    try:
        resume = repository.get_by_user(db, user_id)
        replaced = resume is not None
        if resume is None:
            resume = Resume(user_id=user_id)
            db.add(resume)
        else:
            old_key = resume.storage_key
        resume.storage_key = new_key
        resume.original_filename = file.display_name
        resume.file_format = file.file_format
        resume.content_type = file.content_type
        resume.size_bytes = len(file.data)
        resume.sha256 = file.sha256
        resume.page_count = file.page_count
        resume.extraction_status = extracted.status
        resume.extraction_error = extracted.error_code
        resume.text_characters = len(extracted.text)
        resume.suggestions = suggestions
        resume.applied_at = None
        db.commit()
    except Exception:
        db.rollback()
        storage.delete(new_key)  # don't leave an unreferenced file behind
        raise
    if old_key:
        _remove_files([old_key])
    db.refresh(resume)
    logger.info(
        "Resume stored: user=%s format=%s bytes=%d extraction=%s replaced=%s",
        user_id,
        file.file_format.value,
        len(file.data),
        extracted.status.value,
        replaced,
    )
    return resume, replaced


def resume_file(db: Session, user_id: uuid.UUID) -> tuple[Path, Resume]:
    """Internal path of the caller's file, for streaming. The path is never sent to clients."""
    resume = get_resume(db, user_id)
    storage = get_resume_storage()
    if not storage.exists(resume.storage_key):
        logger.warning("Resume file missing from storage: resume=%s", resume.id)
        raise NotFoundError("The stored resume file is missing; please upload it again.",
                            code="resume_file_missing")  # fmt: skip
    return storage.file_path(resume.storage_key), resume


def delete_resume(db: Session, user_id: uuid.UUID) -> None:
    resume = get_resume(db, user_id)
    key = resume.storage_key
    db.delete(resume)
    db.commit()
    _remove_files([key])
    logger.info("Resume deleted: user=%s", user_id)


def apply_to_profile(db: Session, user_id: uuid.UUID, request: ResumeApplyRequest) -> dict:
    """Apply ONLY the values the user sent (after reviewing the suggestions)."""
    resume = get_resume(db, user_id)
    result = profiles_service.apply_approved_update(
        db,
        user_id,
        career_stage=request.career_stage,
        update=request.profile,
        skills=request.skills,
    )
    resume = get_resume(db, user_id)
    resume.applied_at = datetime.now(UTC)
    db.commit()
    logger.info(
        "Resume data applied: user=%s fields=%d skills_added=%d",
        user_id,
        len(result["applied_fields"]),
        len(result["skills_added"]),
    )
    return result


# --- account cleanup -------------------------------------------------------------------------


def storage_keys_for_users(db: Session, user_ids: list[uuid.UUID]) -> list[str]:
    """Collect file keys BEFORE deleting users (the DB rows go away via CASCADE)."""
    return repository.storage_keys_for_users(db, user_ids)


def remove_files(keys: list[str]) -> None:
    _remove_files(keys)


def _remove_files(keys: list[str]) -> None:
    storage = get_resume_storage()
    for key in keys:
        try:
            storage.delete(key)
        except OSError as exc:  # the orphan sweeper will retry later
            logger.warning("Could not delete a resume file (%s)", type(exc).__name__)


def sweep_orphan_files(db: Session, *, dry_run: bool = False) -> list[str]:
    """Delete stored files that no resume row references (e.g. after a crash or a raw SQL
    delete). Files younger than ORPHAN_GRACE_SECONDS are left alone."""
    referenced = repository.all_storage_keys(db)
    storage = get_resume_storage()
    orphans = [
        key
        for key in storage.list_keys(older_than_seconds=ORPHAN_GRACE_SECONDS)
        if key not in referenced
    ]
    if not dry_run:
        _remove_files(orphans)
    return orphans
