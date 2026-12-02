"""Application settings, loaded from environment variables and the project-root `.env` file.

Use `get_settings()` everywhere instead of reading `os.environ` directly. Real environment
variables take priority over values in `.env`.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

# config.py -> core -> app -> backend -> project root
PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",  # .env also holds docker-compose-only values (e.g. POSTGRES_PASSWORD)
    )

    app_name: str = "CareerMatch API"
    environment: Literal["development", "test", "production"] = "development"
    api_v1_prefix: str = "/api/v1"

    database_url: str
    # Optional explicit test DB URL; by default derived from DATABASE_URL (see below).
    test_database_url_override: str | None = None

    # --- Auth ---
    # Required, no default: the app refuses to start without a real secret.
    # Generate one with: python -c "import secrets; print(secrets.token_urlsafe(64))"
    jwt_secret_key: SecretStr = Field(min_length=32)
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_issuer: str = "careermatch"
    access_token_expire_minutes: int = Field(default=60, gt=0)
    guest_session_hours: int = Field(default=24, gt=0)

    # --- Semantic matching (local sentence-transformers model; no external services) ---
    semantic_matching_enabled: bool = True
    # Must produce 384-dimensional vectors (the pgvector column size).
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    # False = offline only: use the locally cached model, never download.
    embedding_allow_download: bool = False
    # Start loading the model in a background thread at startup (startup never waits for it).
    embedding_warmup_on_startup: bool = True

    # --- Resume uploads (Milestone 7) ---
    # Private storage directory. Never served by the app; keep it outside any public web root.
    resume_storage_dir: Path = PROJECT_ROOT / "var" / "resumes"
    resume_max_bytes: int = Field(default=5 * 1024 * 1024, gt=0)  # 5 MiB per file
    resume_max_pdf_pages: int = Field(default=30, gt=0)
    # Hard cap on any request body (multipart overhead included); checked before parsing.
    max_request_bytes: int = Field(default=6 * 1024 * 1024, gt=0)

    # --- Abuse protection (per client IP, in-memory; see app/core/rate_limit.py) ---
    rate_limit_enabled: bool = True
    rate_limit_login_per_minute: int = Field(default=10, gt=0)
    rate_limit_register_per_hour: int = Field(default=20, gt=0)
    rate_limit_guest_per_hour: int = Field(default=30, gt=0)

    # --- Frontend (Milestone 9) ---
    # Browser origins allowed to call the API (JSON list in .env). Empty list = no CORS headers.
    # The Vite dev server proxies /api, so CORS is only needed when the frontend calls the API
    # on a different origin (e.g. VITE_API_BASE_URL=http://localhost:8000).
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def test_database_url(self) -> str:
        """URL of the separate test database (same server, database name + `_test`)."""
        if self.test_database_url_override:
            return self.test_database_url_override
        url = make_url(self.database_url)
        return url.set(database=f"{url.database}_test").render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # required values come from env/.env
