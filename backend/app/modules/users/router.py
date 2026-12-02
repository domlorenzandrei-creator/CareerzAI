from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.users import service
from app.modules.users.schemas import UserRead

router = APIRouter(prefix="/me", tags=["me"])


@router.get("", response_model=UserRead, summary="The authenticated user (registered or guest)")
def read_me(current_user: CurrentUser) -> UserRead:
    # Identity comes only from the verified token. There is deliberately no /users/{id} route.
    return UserRead.model_validate(current_user)


@router.delete(
    "",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete my account and all my data",
    description=(
        "Permanently deletes your account, profile, skills, stored resume file and extracted "
        "data, and cached embeddings. Your token stops working immediately."
    ),
)
def delete_me(current_user: CurrentUser, db: Annotated[Session, Depends(get_db)]) -> Response:
    service.delete_account(db, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
