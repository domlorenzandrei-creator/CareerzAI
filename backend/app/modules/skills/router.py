from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.skills import service
from app.modules.skills.schemas import SkillRead

router = APIRouter(prefix="/skills", tags=["skills"])


@router.get(
    "",
    response_model=list[SkillRead],
    summary="Search the shared skill vocabulary (public reference data)",
)
def search_skills(
    db: Annotated[Session, Depends(get_db)],
    q: Annotated[
        str | None, Query(max_length=100, description="Matches name, slug, or alias")
    ] = None,
    category: Annotated[str | None, Query(max_length=50)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[SkillRead]:
    return [SkillRead.model_validate(s) for s in service.search_skills(db, q, category, limit)]
