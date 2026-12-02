from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth import service
from app.modules.auth.schemas import (
    GuestSessionResponse,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
)
from app.modules.users.schemas import UserRead

router = APIRouter(prefix="/auth", tags=["auth"])

DB = Annotated[Session, Depends(get_db)]

_errors_401 = {401: {"description": "Invalid credentials"}}


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a registered account",
    responses={409: {"description": "Email already registered"}},
)
def register(payload: RegisterRequest, db: DB) -> UserRead:
    user = service.register(
        db, email=str(payload.email), password=payload.password.get_secret_value()
    )
    return UserRead.model_validate(user)


@router.post(
    "/login", response_model=TokenResponse, summary="Get an access token", responses=_errors_401
)
def login(payload: LoginRequest, db: DB) -> TokenResponse:
    return service.login(db, email=str(payload.email), password=payload.password.get_secret_value())


@router.post(
    "/guest",
    response_model=GuestSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start a temporary guest session (no sign-up)",
)
def start_guest_session(db: DB) -> GuestSessionResponse:
    return service.start_guest_session(db)
