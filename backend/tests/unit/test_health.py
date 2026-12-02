"""Health endpoint tests that need no real database."""

from collections.abc import Iterator

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app import __version__
from app.core.database import get_db
from app.main import app


class BrokenSession:
    """Stands in for a Session whose database is unreachable."""

    def execute(self, *args, **kwargs):
        raise OperationalError("SELECT 1", {}, Exception("connection refused: secret-host"))


def test_liveness_returns_ok() -> None:
    response = TestClient(app).get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"] == __version__


def test_db_health_returns_503_without_leaking_details_when_db_is_down() -> None:
    def broken_db() -> Iterator[BrokenSession]:
        yield BrokenSession()

    app.dependency_overrides[get_db] = broken_db
    try:
        response = TestClient(app).get("/api/v1/health/db")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "unavailable", "pgvector": None}
    assert "secret-host" not in response.text


def test_openapi_schema_lists_health_endpoints() -> None:
    paths = TestClient(app).get("/openapi.json").json()["paths"]
    assert "/api/v1/health" in paths
    assert "/api/v1/health/db" in paths
