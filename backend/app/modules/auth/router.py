from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import rate_limit
from app.modules.auth import service
from app.modules.auth.dependencies import CurrentUser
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
_429 = {429: {"description": "Too many attempts from this address; see Retry-After"}}


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a registered account",
    responses={409: {"description": "Email already registered"}, **_429},
    dependencies=[Depends(rate_limit("register"))],
)
def register(payload: RegisterRequest, db: DB) -> UserRead:
    user = service.register(
        db, email=str(payload.email), password=payload.password.get_secret_value()
    )
    return UserRead.model_validate(user)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Get an access token",
    responses={**_errors_401, **_429},
    dependencies=[Depends(rate_limit("login"))],
)
def login(payload: LoginRequest, db: DB) -> TokenResponse:
    return service.login(db, email=str(payload.email), password=payload.password.get_secret_value())


@router.post(
    "/guest",
    response_model=GuestSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start a temporary guest session (no sign-up)",
    responses=_429,
    dependencies=[Depends(rate_limit("guest"))],
)
def start_guest_session(db: DB) -> GuestSessionResponse:
    return service.start_guest_session(db)


@router.post(
    "/guest/convert",
    response_model=GuestSessionResponse,
    summary="Turn my guest session into a registered account, keeping my data",
    description=(
        "For guests only. Sets an email and password on the current guest account (same user, "
        "so profile, resume, saved jobs and feedback are kept) and removes its expiry. Returns "
        "a new access token."
    ),
    responses={409: {"description": "Email taken, or not a guest"}, **_429},
    dependencies=[Depends(rate_limit("register"))],
)
def convert_guest(
    payload: RegisterRequest, current_user: CurrentUser, db: DB
) -> GuestSessionResponse:
    return service.convert_guest(
        db,
        current_user,
        email=str(payload.email),
        password=payload.password.get_secret_value(),
    )
