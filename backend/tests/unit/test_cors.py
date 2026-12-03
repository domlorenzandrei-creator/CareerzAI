"""CORS: only configured browser origins may call the API from another origin."""

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app


def test_allowed_origin_gets_cors_headers() -> None:
    origin = get_settings().cors_origins[0]
    r = TestClient(app).options(
        "/api/v1/health",
        headers={"Origin": origin, "Access-Control-Request-Method": "GET",
                 "Access-Control-Request-Headers": "authorization"},
    )  # fmt: skip
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == origin
    assert "access-control-allow-credentials" not in r.headers  # bearer tokens, no cookies


def test_unknown_origin_gets_no_cors_headers() -> None:
    r = TestClient(app).get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert r.status_code == 200
    assert "access-control-allow-origin" not in r.headers
