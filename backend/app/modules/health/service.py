import logging

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import __version__
from app.core.config import get_settings
from app.modules.health.schemas import DatabaseHealthRead, HealthRead

logger = logging.getLogger(__name__)


def get_app_health() -> HealthRead:
    settings = get_settings()
    return HealthRead(
        status="ok", app=settings.app_name, version=__version__, environment=settings.environment
    )


def get_database_health(db: Session) -> DatabaseHealthRead:
    """Run a trivial query and report whether pgvector is enabled. Never raises."""
    try:
        db.execute(text("SELECT 1"))
        pgvector = db.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        ).scalar_one_or_none()
    except SQLAlchemyError:
        # Log details server-side only; don't leak connection info to API clients.
        logger.exception("Database health check failed")
        return DatabaseHealthRead(status="unavailable", database="unavailable", pgvector=None)
    return DatabaseHealthRead(status="ok", database="ok", pgvector=pgvector)
