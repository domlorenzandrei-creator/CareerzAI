"""Integration tests against the real Docker PostgreSQL test database."""

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session


def test_db_health_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health/db")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["pgvector"]  # enabled by the first migration


def test_tests_run_against_separate_test_database(db_session: Session) -> None:
    name = db_session.execute(text("SELECT current_database()")).scalar_one()
    assert name.endswith("_test")


def test_server_is_postgres_16(db_session: Session) -> None:
    version = db_session.execute(text("SHOW server_version")).scalar_one()
    assert version.startswith("16.")


def test_test_transactions_are_rolled_back(db_session: Session) -> None:
    """Paired with the fixture: data written here must not exist in the next test."""
    db_session.execute(text("INSERT INTO skills (name, slug) VALUES ('Rollback', 'rollback')"))
    db_session.commit()  # becomes a SAVEPOINT release, the outer transaction still rolls back
    assert db_session.execute(text("SELECT count(*) FROM skills")).scalar_one() == 1


def test_previous_test_data_is_gone(db_session: Session) -> None:
    assert db_session.execute(text("SELECT count(*) FROM skills")).scalar_one() == 0
