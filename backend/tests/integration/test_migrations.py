"""Migration behaviour on the test database (never the development database)."""

from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect, text

from app.db.base import Base
from tests.conftest import alembic_config

APP_TABLES = set(Base.metadata.tables)


def _tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names()) - {"alembic_version"}


def test_single_linear_history(test_database_url: str) -> None:
    script = ScriptDirectory.from_config(alembic_config(test_database_url))
    assert len(script.get_heads()) == 1, "multiple heads: merge migrations"


def test_database_is_at_head(test_engine: Engine, test_database_url: str) -> None:
    head = ScriptDirectory.from_config(alembic_config(test_database_url)).get_current_head()
    with test_engine.connect() as conn:
        current = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert current == head


def test_pgvector_extension_enabled(test_engine: Engine) -> None:
    with test_engine.connect() as conn:
        version = conn.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        ).scalar_one_or_none()
        assert version is not None
        # The type actually works:
        distance = conn.execute(text("SELECT '[1,0]'::vector <=> '[0,1]'::vector")).scalar_one()
    assert distance == 1.0


def test_all_model_tables_exist(test_engine: Engine) -> None:
    assert _tables(test_engine) == APP_TABLES


def test_migrations_match_models(test_database_url: str) -> None:
    """Fails if ORM models changed without a matching Alembic migration."""
    command.check(alembic_config(test_database_url))


def test_downgrade_to_base_and_upgrade_again(test_engine: Engine, test_database_url: str) -> None:
    """Every migration can be reversed and re-applied (leaves the DB at head)."""
    cfg = alembic_config(test_database_url)
    test_engine.dispose()  # release pooled connections before DDL
    try:
        command.downgrade(cfg, "base")
        assert _tables(test_engine) == set()
        command.upgrade(cfg, "head")
        assert _tables(test_engine) == APP_TABLES
    finally:
        command.upgrade(cfg, "head")  # always leave the test DB usable for other tests
