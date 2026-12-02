"""/me/recommendations: job recommendations for the authenticated caller's own profile."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.recommendations import service
from app.modules.recommendations.schemas import (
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
