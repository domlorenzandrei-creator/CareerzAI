"""Shared pytest fixtures.

Unit tests (tests/unit) must not touch the database.
Integration tests (tests/integration) use a SEPARATE database, `<dbname>_test`, on the same
Docker PostgreSQL server. It is created automatically and migrated to `head` once per session.
The development database is never used by tests.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import rate_limits
from app.main import app
from app.modules.resumes.storage import LocalResumeStorage, override_resume_storage
from app.modules.skills.models import Skill
from app.modules.skills.schemas import SkillSeed
from app.modules.skills.service import seed_skills
from app.modules.users.service import set_admin
from app.shared.embeddings import clear_embedder_override, override_embedder
from tests.fakes import FakeEmbedder

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _semantic_off_by_default():
    """Never load the real language model in tests. Semantic matching is disabled unless a test
    opts in with the `fake_embedder` fixture (or an explicit override)."""
    override_embedder(None)
    yield
    clear_embedder_override()


@pytest.fixture(autouse=True)
def resume_storage(tmp_path) -> Iterator[LocalResumeStorage]:
    """Every test stores resume files in its own temporary directory (never in var/)."""
    storage = LocalResumeStorage(tmp_path / "resume-storage")
    override_resume_storage(storage)
    yield storage
    override_resume_storage(None)


@pytest.fixture(autouse=True)
def _rate_limits_off_by_default():
    """Many tests register/log in repeatedly from the same test client address. Rate limiting is
    off unless a test opts in with the `rate_limited` fixture; counters never leak between tests."""
    rate_limits.enabled = False
    rate_limits.reset()
    yield
    rate_limits.enabled = get_settings().rate_limit_enabled
    rate_limits.reset()


@pytest.fixture
def rate_limited():
    rate_limits.enabled = True
    return rate_limits


@pytest.fixture
def fake_embedder() -> FakeEmbedder:
    embedder = FakeEmbedder()
    override_embedder(embedder)
    return embedder


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if "integration" in item.path.parts:
            item.add_marker(pytest.mark.integration)


def alembic_config(database_url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["database_url"] = database_url
    cfg.attributes["configure_logger"] = False  # keep pytest's logging setup intact
    return cfg


def _ensure_database_exists(database_url: str) -> None:
    url = make_url(database_url)
    if not (url.database or "").endswith("_test"):
        raise RuntimeError(f"Refusing to use non-test database {url.database!r} for tests")
    # Connect to the server's maintenance DB to create the test DB if needed.
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
            ).scalar()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    finally:
        admin.dispose()


@pytest.fixture(scope="session")
def test_database_url() -> str:
    url = get_settings().test_database_url
    _ensure_database_exists(url)
    command.upgrade(alembic_config(url), "head")
    return url


@pytest.fixture(scope="session")
def test_engine(test_database_url: str) -> Iterator[Engine]:
    engine = create_engine(test_database_url, pool_pre_ping=True)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(test_engine: Engine) -> Iterator[Session]:
    """A session wrapped in an outer transaction that is ALWAYS rolled back after the test.

    `join_transaction_mode="create_savepoint"` turns the code's own `commit()`/`rollback()` into
    SAVEPOINT operations, so application code behaves normally but nothing persists. Every
    test starts from an empty (migrated) database.
    """
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        autoflush=False,
        expire_on_commit=False,
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    """API client whose `get_db` dependency uses the per-test rolled-back session."""

    def override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def skills(db_session: Session) -> dict[str, Skill]:
    """A small skill vocabulary (subset of data/skills.json) for profile tests."""
    entries = [
        SkillSeed(name="Python", slug="python", category="programming_language", aliases=["py"]),
        SkillSeed(
            name="PostgreSQL", slug="postgresql", category="database", aliases=["postgres", "psql"]
        ),
        SkillSeed(name="Docker", slug="docker", category="cloud_devops"),
        SkillSeed(name="React", slug="react", category="frontend", aliases=["react.js"]),
        SkillSeed(name="SQL", slug="sql", category="database"),
    ]
    seed_skills(db_session, entries)
    return {s.slug: s for s in db_session.scalars(select(Skill))}


DEFAULT_PASSWORD = "correct-horse-battery"


def register_and_login(
    client: TestClient, email: str, password: str = DEFAULT_PASSWORD
) -> dict[str, str]:
    """Create an account and return its Authorization header."""
    r = client.post("/api/v1/auth/register", json={"email": email, "password": password})
    assert r.status_code == 201, r.text
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


ADMIN_EMAIL = "admin@example.com"


@pytest.fixture
def admin_headers(client: TestClient, db_session: Session) -> dict[str, str]:
    """A registered user promoted the same way operators do it (users_service.set_admin)."""
    headers = register_and_login(client, ADMIN_EMAIL)
    set_admin(db_session, ADMIN_EMAIL, True)
    return headers


def job_payload(**overrides) -> dict:
    """A valid POST /admin/jobs body."""
    payload = {
        "title": "Backend Engineer",
        "company_name": "Acme Sample Co",
        "description": "Build and run APIs for a sample company. " * 2,
        "category": "backend",
        "work_mode": "remote",
        "employment_type": "full_time",
        "seniority": "entry",
        "required_skills": [{"skill": "python"}],
    }
    return payload | overrides
