"""/me/resume: the authenticated caller's own resume. No endpoint takes a user or resume id."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.resumes import service
from app.modules.resumes.schemas import (
    ExtractionReview,
    ResumeApplyRequest,
    ResumeApplyResult,
    ResumeRead,
    ResumeUploadResponse,
)

router = APIRouter(prefix="/me/resume", tags=["resume"])

DB = Annotated[Session, Depends(get_db)]

_404 = {404: {"description": "No resume uploaded"}}
_UPLOAD_ERRORS = {
    413: {"description": "File larger than the limit (default 5 MB)"},
    415: {"description": "Not a .pdf/.docx, or declared MIME type doesn't match"},
    422: {"description": "Empty, malformed, encrypted, macro-enabled, or content mismatch"},
}


@router.put(
    "",
    response_model=ResumeUploadResponse,
    summary="Upload or replace my resume (PDF or DOCX)",
    description=(
        "Stores the file privately, extracts text locally (no OCR, no external services) and "
        "returns *suggestions* for review. Your profile is NOT changed. Use "
        "POST /me/resume/apply with the values you approve."
    ),
    responses=_UPLOAD_ERRORS,
)
def upload_resume(
    current_user: CurrentUser,
    db: DB,
    file: Annotated[UploadFile, File(description="PDF or DOCX, max 5 MB")],
) -> ResumeUploadResponse:
    # Sync endpoint (runs in the threadpool: parsing is CPU/DB work). Read at most limit+1
    # bytes, enough to detect "too large" without holding an arbitrarily big body in memory.
    data = file.file.read(get_settings().resume_max_bytes + 1)
    resume, replaced = service.upload_resume(
        db, current_user.id, filename=file.filename, content_type=file.content_type, data=data
    )
    return ResumeUploadResponse(
        replaced=replaced,
        resume=ResumeRead.from_model(resume),
        review=ExtractionReview(status=resume.extraction_status, suggestions=resume.suggestions),
    )


@router.get("", response_model=ResumeRead, summary="My resume's metadata", responses=_404)
def get_resume(current_user: CurrentUser, db: DB) -> ResumeRead:
    return ResumeRead.from_model(service.get_resume(db, current_user.id))


@router.get(
    "/extraction",
    response_model=ExtractionReview,
    summary="Extracted suggestions to review",
    responses=_404,
)
def get_extraction(current_user: CurrentUser, db: DB) -> ExtractionReview:
    resume = service.get_resume(db, current_user.id)
    return ExtractionReview(status=resume.extraction_status, suggestions=resume.suggestions)


@router.get(
    "/file",
    summary="Download my resume file",
    response_class=FileResponse,
    responses={**_404, 200: {"content": {"application/pdf": {}, "application/octet-stream": {}}}},
)
def download_resume(current_user: CurrentUser, db: DB) -> FileResponse:
    path, resume = service.resume_file(db, current_user.id)
    return FileResponse(
        path,
        media_type=resume.content_type,
        # Fixed name: user-supplied names never reach response headers.
        filename=f"resume.{resume.file_format.value}",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


@router.post(
    "/apply",
    response_model=ResumeApplyResult,
    summary="Apply reviewed, user-approved values to my profile",
    responses={**_404, 422: {"description": "Invalid values, unknown skill, or no profile"}},
)
def apply_resume(
    payload: ResumeApplyRequest, current_user: CurrentUser, db: DB
) -> ResumeApplyResult:
    return ResumeApplyResult(**service.apply_to_profile(db, current_user.id, payload))


@router.delete(
    "",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete my resume (file and extracted data)",
    responses=_404,
)
def delete_resume(current_user: CurrentUser, db: DB) -> Response:
    service.delete_resume(db, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
