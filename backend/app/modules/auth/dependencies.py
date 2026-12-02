"""FastAPI dependencies for protected endpoints.

Usage:
    @router.get("/something")
    def handler(current_user: CurrentUser): ...

`current_user` is the ONLY source of "who is calling". Never accept a user id from the path,
query, body, or headers for user-owned data; filter every query by `current_user.id`.
"""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.modules.auth import service
from app.modules.users.models import User

# auto_error=False: we raise our own AuthenticationError so the response format is consistent.
bearer_scheme = HTTPBearer(auto_error=False, description="JWT from /auth/login or /auth/guest")


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    if credentials is None:
        raise AuthenticationError()
    return service.get_user_from_token(db, credentials.credentials)


def get_current_registered_user(current_user: Annotated[User, Depends(get_current_user)]) -> User:
    """For features that need a permanent account (guests get 403)."""
    if current_user.is_guest:
        raise PermissionDeniedError(
            "A registered account is required", code="registration_required"
        )
    return current_user


def get_current_admin(current_user: Annotated[User, Depends(get_current_user)]) -> User:
    """Catalogue administration. `is_admin` is re-read from the DB on every request (via
    get_current_user), so revoking admin takes effect immediately."""
    if current_user.is_guest or not current_user.is_admin:
        raise PermissionDeniedError("Administrator access required", code="admin_required")
    return current_user


CurrentUser = Annotated[User, Depends(get_current_user)]
CurrentRegisteredUser = Annotated[User, Depends(get_current_registered_user)]
CurrentAdmin = Annotated[User, Depends(get_current_admin)]
