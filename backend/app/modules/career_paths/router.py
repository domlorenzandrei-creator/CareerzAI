"""Career paths.

- /career-roles                     public reference data (contains no user data)
- /me/career-recommendations        career-fit for the authenticated caller's own profile
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.career_paths import service
from app.modules.career_paths.schemas import (
    CareerRecommendationDetail,
    CareerRecommendationFilters,
    CareerRecommendationPage,
    CareerRoleRead,
    RoleFilters,
    RolePage,
)

DB = Annotated[Session, Depends(get_db)]
Slug = Annotated[str, Path(pattern=r"^[a-z0-9][a-z0-9\-]*$", max_length=100)]

roles_router = APIRouter(prefix="/career-roles", tags=["career paths"])
router = APIRouter(prefix="/me/career-recommendations", tags=["career paths"])

_role_404 = {404: {"description": "Career role not found"}}


@roles_router.get("", response_model=RolePage, summary="Browse career roles (public)")
def list_roles(filters: Annotated[RoleFilters, Query()], db: DB) -> RolePage:
    return service.list_roles(db, filters)


@roles_router.get(
    "/{slug}", response_model=CareerRoleRead, summary="Career role details (public)",
    responses=_role_404,
)  # fmt: skip
def get_role(slug: Slug, db: DB) -> CareerRoleRead:
    return service.get_role(db, slug)


@router.get(
    "",
    response_model=CareerRecommendationPage,
    summary="Career paths ranked for my profile",
    description=(
        "Rule-based career-fit (0–100) from your skills, target roles, field of study and "
        "experience, with strengths, skill gaps and next steps. A planning aid, not hiring odds."
    ),
    responses={404: {"description": "No profile yet"}},
)
def recommend_careers(
    current_user: CurrentUser,
    filters: Annotated[CareerRecommendationFilters, Query()],
    db: DB,
) -> CareerRecommendationPage:
    return service.recommend(db, current_user.id, filters)


@router.get(
    "/{slug}",
    response_model=CareerRecommendationDetail,
    summary="Full career-fit breakdown and learning plan for one career",
    responses={404: {"description": "No profile yet, or career role not found"}},
)
def explain_career(slug: Slug, current_user: CurrentUser, db: DB) -> CareerRecommendationDetail:
    return service.explain(db, current_user.id, slug)
