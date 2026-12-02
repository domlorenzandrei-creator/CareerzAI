"""/me/profile endpoints. The owner is ALWAYS `current_user.id` from the verified token."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.profiles import service
from app.modules.profiles.schemas import (
    ProfileCreate,
    ProfileRead,
    ProfileSkillCreate,
    ProfileSkillRead,
    ProfileSkillUpdate,
    ProfileUpdate,
)

router = APIRouter(prefix="/me/profile", tags=["profile"])

DB = Annotated[Session, Depends(get_db)]

_404 = {404: {"description": "No profile yet (or skill entry not found)"}}


@router.get("", response_model=ProfileRead, summary="Get my profile", responses=_404)
def get_profile(current_user: CurrentUser, db: DB) -> ProfileRead:
    return ProfileRead.model_validate(service.get_profile(db, current_user.id))


@router.post(
    "",
    response_model=ProfileRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create my profile",
    responses={409: {"description": "Profile already exists"}},
)
def create_profile(payload: ProfileCreate, current_user: CurrentUser, db: DB) -> ProfileRead:
    return ProfileRead.model_validate(service.create_profile(db, current_user.id, payload))


@router.patch("", response_model=ProfileRead, summary="Update my profile (partial)", responses=_404)
def update_profile(payload: ProfileUpdate, current_user: CurrentUser, db: DB) -> ProfileRead:
    return ProfileRead.model_validate(service.update_profile(db, current_user.id, payload))


@router.get(
    "/skills", response_model=list[ProfileSkillRead], summary="List my skills", responses=_404
)
def list_skills(current_user: CurrentUser, db: DB) -> list[ProfileSkillRead]:
    return [ProfileSkillRead.model_validate(s) for s in service.list_skills(db, current_user.id)]


@router.post(
    "/skills",
    response_model=ProfileSkillRead,
    status_code=status.HTTP_201_CREATED,
    summary="Add a skill (by name, slug, or alias)",
    responses={**_404, 409: {"description": "Skill already in profile"}},
)
def add_skill(payload: ProfileSkillCreate, current_user: CurrentUser, db: DB) -> ProfileSkillRead:
    return ProfileSkillRead.model_validate(service.add_skill(db, current_user.id, payload))


@router.patch(
    "/skills/{profile_skill_id}",
    response_model=ProfileSkillRead,
    summary="Update a skill's proficiency or years",
    responses=_404,
)
def update_skill(
    profile_skill_id: uuid.UUID, payload: ProfileSkillUpdate, current_user: CurrentUser, db: DB
) -> ProfileSkillRead:
    entry = service.update_skill(db, current_user.id, profile_skill_id, payload)
    return ProfileSkillRead.model_validate(entry)


@router.delete(
    "/skills/{profile_skill_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a skill",
    responses=_404,
)
def remove_skill(profile_skill_id: uuid.UUID, current_user: CurrentUser, db: DB) -> Response:
    service.remove_skill(db, current_user.id, profile_skill_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
