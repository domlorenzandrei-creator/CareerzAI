"""Database engine and session management (synchronous SQLAlchemy 2).

- `engine` holds a connection pool to PostgreSQL. It connects lazily (on first use).
- `get_db` is a FastAPI dependency that gives each request its own session
  and always closes it afterwards.
"""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

engine = create_engine(
    get_settings().database_url,
    pool_pre_ping=True,  # transparently replace dead connections (e.g. after a DB restart)
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
