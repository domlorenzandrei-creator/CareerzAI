"""The e2e launcher must only ever touch a database whose name ends in `_e2e`."""

import pytest

from app.scripts.e2e_server import _ensure_database, e2e_database_url


def test_e2e_database_url_appends_suffix_and_keeps_the_server() -> None:
    url = e2e_database_url("postgresql+psycopg://user:secret@localhost:55432/careermatch")
    assert url == "postgresql+psycopg://user:secret@localhost:55432/careermatch_e2e"


@pytest.mark.parametrize("name", ["careermatch", "careermatch_test", "postgres", "e2e"])
def test_refuses_any_other_database(name: str) -> None:
    with pytest.raises(SystemExit, match="Refusing"):
        _ensure_database(f"postgresql+psycopg://user:secret@localhost:1/{name}")
