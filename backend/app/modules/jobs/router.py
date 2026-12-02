"""Job catalogue endpoints.

- /jobs        public, read-only, active listings only. Contains no user data.
- /admin/jobs  create/update/inspect. Requires an admin (403 for everyone else, incl. guests).
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentAdmin
from app.modules.jobs import service
from app.modules.jobs.models import Job
from app.modules.jobs.schemas import (
    SAMPLE_NOTICE,
    AdminJobFilters,
    AdminJobRead,
    JobCreate,
    JobFilters,
    JobRead,
    JobSummary,
    JobUpdate,
    Page,
)

DB = Annotated[Session, Depends(get_db)]

router = APIRouter(prefix="/jobs", tags=["jobs"])
admin_router = APIRouter(prefix="/admin/jobs", tags=["admin: jobs"])

_404 = {404: {"description": "Job not found"}}
_admin = {401: {"description": "Not authenticated"}, 403: {"description": "Admin only"}}


def _page(jobs: list[Job], total: int, filters: JobFilters, item) -> dict:
    return {
        "items": [item.from_job(j) for j in jobs],
        "total": total,
        "limit": filters.limit,
        "offset": filters.offset,
        "notice": SAMPLE_NOTICE if any(j.is_sample for j in jobs) else None,
    }


@router.get(
    "",
    response_model=Page[JobSummary],
    summary="Browse and search active job listings (public)",
)
def list_jobs(filters: Annotated[JobFilters, Query()], db: DB) -> dict:
    jobs, total = service.list_jobs(db, filters)
    return _page(jobs, total, filters, JobSummary)


@router.get("/{job_id}", response_model=JobRead, summary="Job details (public)", responses=_404)
def get_job(job_id: uuid.UUID, db: DB) -> JobRead:
    return JobRead.from_job(service.get_job(db, job_id))


@admin_router.get(
    "",
    response_model=Page[AdminJobRead],
    summary="List all jobs, including inactive (admin)",
    responses=_admin,
)
def admin_list_jobs(_: CurrentAdmin, filters: Annotated[AdminJobFilters, Query()], db: DB) -> dict:
    jobs, total = service.list_jobs(db, filters)
    return _page(jobs, total, filters, AdminJobRead)


@admin_router.post(
    "",
    response_model=AdminJobRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a job listing (admin)",
    responses={**_admin, 409: {"description": "source_key already used"}},
)
def admin_create_job(_: CurrentAdmin, payload: JobCreate, db: DB) -> AdminJobRead:
    return AdminJobRead.from_job(service.create_job(db, payload))


@admin_router.get(
    "/{job_id}",
    response_model=AdminJobRead,
    summary="Job details incl. inactive (admin)",
    responses={**_admin, **_404},
)
def admin_get_job(_: CurrentAdmin, job_id: uuid.UUID, db: DB) -> AdminJobRead:
    return AdminJobRead.from_job(service.get_job(db, job_id, include_inactive=True))


@admin_router.patch(
    "/{job_id}",
    response_model=AdminJobRead,
    summary="Update a job listing; set is_active=false to unpublish (admin)",
    responses={**_admin, **_404},
)
def admin_update_job(
    _: CurrentAdmin, job_id: uuid.UUID, payload: JobUpdate, db: DB
) -> AdminJobRead:
    return AdminJobRead.from_job(service.update_job(db, job_id, payload))
