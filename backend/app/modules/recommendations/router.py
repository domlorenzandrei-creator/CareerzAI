"""/me/recommendations: job recommendations for the authenticated caller's own profile."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.recommendations import service
from app.modules.recommendations.schemas import (
    FeedbackRead,
    FeedbackWrite,
    RecommendationDetail,
    RecommendationFilters,
    RecommendationPage,
)

router = APIRouter(prefix="/me/recommendations", tags=["recommendations"])

DB = Annotated[Session, Depends(get_db)]

_404 = {404: {"description": "No profile yet, or job not found"}}


@router.get(
    "",
    response_model=RecommendationPage,
    summary="Ranked job recommendations for my profile",
    description=(
        "Hard requirements decide eligibility (eligible / stretch / ineligible); a weighted, "
        "career-stage-aware score (0–100) measures compatibility; potential shows the score "
        "reachable by closing skill gaps. Scores describe profile fit, not hiring odds."
    ),
    responses=_404,
)
def list_recommendations(
    current_user: CurrentUser,
    filters: Annotated[RecommendationFilters, Query()],
    db: DB,
) -> RecommendationPage:
    return service.recommend(db, current_user.id, filters)


@router.get(
    "/{job_id}",
    response_model=RecommendationDetail,
    summary="Full score breakdown for one job",
    responses=_404,
)
def explain_recommendation(
    job_id: uuid.UUID, current_user: CurrentUser, db: DB
) -> RecommendationDetail:
    return service.explain(db, current_user.id, job_id)


@router.put(
    "/{job_id}/feedback",
    response_model=FeedbackRead,
    summary="Tell us whether a recommended job is relevant to you",
    description=(
        "Stores your verdict on this job. 'not_relevant' hides it from your recommendation list "
        "(see include_dismissed). Feedback never changes any score."
    ),
    responses={404: {"description": "Job not found or no longer active"}},
)
def set_feedback(
    job_id: uuid.UUID, payload: FeedbackWrite, current_user: CurrentUser, db: DB
) -> FeedbackRead:
    return service.set_feedback(db, current_user.id, job_id, payload)


@router.delete(
    "/{job_id}/feedback",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove my feedback on a job (un-hides it)",
    responses={404: {"description": "No feedback for this job"}},
)
def clear_feedback(job_id: uuid.UUID, current_user: CurrentUser, db: DB) -> Response:
    service.clear_feedback(db, current_user.id, job_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
