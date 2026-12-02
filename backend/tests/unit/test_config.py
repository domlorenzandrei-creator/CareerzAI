import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings

DEV_URL = "postgresql+psycopg://user:pw@localhost:55432/careermatch"


TEST_SECRET = "x" * 32


def make_settings(**kwargs) -> Settings:
    # _env_file=None: ignore the real .env so the test is deterministic.
    kwargs.setdefault("jwt_secret_key", TEST_SECRET)
    return Settings(_env_file=None, **kwargs)


def test_test_database_url_is_derived_from_database_url() -> None:
    settings = make_settings(database_url=DEV_URL)
    assert settings.test_database_url == (
        "postgresql+psycopg://user:pw@localhost:55432/careermatch_test"
    )


def test_explicit_test_database_url_wins() -> None:
    override = "postgresql+psycopg://u:p@localhost:55432/other_test"
    settings = make_settings(database_url=DEV_URL, test_database_url_override=override)
    assert settings.test_database_url == override


def test_defaults() -> None:
    settings = make_settings(database_url=DEV_URL)
    assert settings.api_v1_prefix == "/api/v1"
    assert settings.environment == "development"


def test_environment_variables_override_defaults(monkeypatch) -> None:
    monkeypatch.setenv("APP_NAME", "Custom")
    monkeypatch.setenv("ENVIRONMENT", "test")
    settings = make_settings(database_url=DEV_URL)
    assert settings.app_name == "Custom"
    assert settings.environment == "test"


def test_jwt_secret_is_required_and_long_enough() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url=DEV_URL)  # missing
    with pytest.raises(ValidationError):
        make_settings(database_url=DEV_URL, jwt_secret_key="too-short")


def test_jwt_secret_is_masked_in_repr() -> None:
    settings = make_settings(database_url=DEV_URL)
    assert TEST_SECRET not in repr(settings)
    assert TEST_SECRET not in str(settings.model_dump())


def test_get_settings_is_cached() -> None:
    assert get_settings() is get_settings()
