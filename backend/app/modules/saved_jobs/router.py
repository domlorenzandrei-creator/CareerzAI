"""/me/saved-jobs: the caller's bookmarked job listings. No endpoint takes a user id."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.saved_jobs import service
from app.modules.saved_jobs.schemas import SavedJobPage, SavedJobRead

router = APIRouter(prefix="/me/saved-jobs", tags=["saved jobs"])

DB = Annotated[Session, Depends(get_db)]


@router.get("", response_model=SavedJobPage, summary="My saved jobs, newest first")
def list_saved_jobs(
    current_user: CurrentUser,
    db: DB,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=1000)] = 0,
) -> SavedJobPage:
    return service.list_saved(db, current_user.id, limit, offset)


@router.put(
    "/{job_id}",
    response_model=SavedJobRead,
    summary="Save a job (idempotent: 201 when newly saved, 200 if it already was)",
    responses={
        201: {"description": "Saved", "model": SavedJobRead},
        404: {"description": "Job not found or no longer active"},
        422: {"description": "Saved-jobs limit reached"},
    },
)
def save_job(
    job_id: uuid.UUID, current_user: CurrentUser, db: DB, response: Response
) -> SavedJobRead:
    saved, created = service.save(db, current_user.id, job_id)
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return saved


@router.delete(
    "/{job_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a job from my saved jobs",
    responses={404: {"description": "Not in your saved jobs"}},
)
def unsave_job(job_id: uuid.UUID, current_user: CurrentUser, db: DB) -> Response:
    service.unsave(db, current_user.id, job_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
