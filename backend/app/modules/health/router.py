from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.health import service
from app.modules.health.schemas import DatabaseHealthRead, HealthRead

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=HealthRead, summary="Liveness: is the API process running?")
def health() -> HealthRead:
    return service.get_app_health()


@router.get(
    "/db",
    response_model=DatabaseHealthRead,
    summary="Readiness: can the API reach PostgreSQL?",
    responses={503: {"model": DatabaseHealthRead, "description": "Database unreachable"}},
)
def health_db(response: Response, db: Session = Depends(get_db)) -> DatabaseHealthRead:
    result = service.get_database_health(db)
    if result.status != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result
