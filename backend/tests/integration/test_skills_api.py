"""Skill vocabulary: lookup, search endpoint, and seeding."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import UnprocessableError
from app.modules.skills.models import Skill, SkillAlias
from app.modules.skills.schemas import SkillSeed
from app.modules.skills.service import (
    find_skill,
    load_seed_file,
    resolve_skill,
    seed_skills,
)

SKILLS = "/api/v1/skills"


@pytest.mark.parametrize("text", ["postgresql", "PostgreSQL", "  postgres ", "PSQL"])
def test_find_skill_by_slug_name_or_alias(db_session: Session, skills, text: str) -> None:
    assert find_skill(db_session, text).slug == "postgresql"


def test_resolve_unknown_skill_raises_422(db_session: Session, skills) -> None:
    with pytest.raises(UnprocessableError) as exc_info:
        resolve_skill(db_session, "basket weaving")
    assert exc_info.value.code == "unknown_skill"
    assert find_skill(db_session, "   ") is None


def test_search_is_public_and_matches_aliases(client: TestClient, skills) -> None:
    r = client.get(SKILLS, params={"q": "postgres"})  # no token
    assert r.status_code == 200
    assert [s["slug"] for s in r.json()] == ["postgresql"]
    assert set(r.json()[0]) == {"id", "name", "slug", "category"}

    assert [s["slug"] for s in client.get(SKILLS, params={"q": "react.js"}).json()] == ["react"]


def test_search_filters_and_limits(client: TestClient, skills) -> None:
    db_skills = client.get(SKILLS, params={"category": "database"}).json()
    assert [s["slug"] for s in db_skills] == ["postgresql", "sql"]  # sorted by name
    assert len(client.get(SKILLS, params={"limit": 2}).json()) == 2
    assert len(client.get(SKILLS).json()) == 5


def test_search_treats_wildcards_literally(client: TestClient, skills) -> None:
    assert client.get(SKILLS, params={"q": "%"}).json() == []
    assert client.get(SKILLS, params={"q": "_"}).json() == []


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 51}, {"q": "x" * 101}])
def test_search_validates_params(client: TestClient, params: dict) -> None:
    r = client.get(SKILLS, params=params)
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"


def test_full_seed_file_is_idempotent_and_every_alias_resolves(db_session: Session) -> None:
    entries = load_seed_file()
    first = seed_skills(db_session, entries)
    assert first.skills_created == len(entries)
    second = seed_skills(db_session, entries)
    assert (second.skills_created, second.skills_updated, second.aliases_created) == (0, 0, 0)

    for entry in entries:
        for text in [entry.name, entry.slug, *entry.aliases]:
            assert find_skill(db_session, text).slug == entry.slug, text


def test_seed_updates_changed_names_and_never_deletes(db_session: Session, skills) -> None:
    result = seed_skills(
        db_session, [SkillSeed(name="Python 3", slug="python", category="programming_language")]
    )
    assert result.skills_updated == 1
    assert db_session.scalar(select(func.count()).select_from(Skill)) == 5
    assert db_session.scalar(select(func.count()).select_from(SkillAlias)) == 4


def test_seed_rejects_alias_owned_by_another_skill(db_session: Session, skills) -> None:
    with pytest.raises(ValueError, match="already belongs"):
        seed_skills(db_session, [SkillSeed(name="Pascal", slug="pascal", aliases=["py"])])
