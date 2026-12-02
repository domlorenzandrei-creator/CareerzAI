"""Schema conventions checked on SQLAlchemy metadata alone (no database needed)."""

import pytest
from sqlalchemy import DateTime, ForeignKeyConstraint, UniqueConstraint, Uuid

import app.db.models  # noqa: F401  (register all models)
from app.db.base import Base
from app.db.types import str_enum
from app.shared.enums import CareerStage, EducationLevel

TABLES = list(Base.metadata.sorted_tables)


def test_expected_tables_registered() -> None:
    assert {t.name for t in TABLES} == {
        "users",
        "skills",
        "skill_aliases",
        "candidate_profiles",
        "profile_skills",
        "jobs",
        "job_skills",
        "job_embeddings",
        "profile_embeddings",
        "resumes",
        "saved_jobs",
        "recommendation_feedback",
    }


@pytest.mark.parametrize("table", TABLES, ids=lambda t: t.name)
def test_uuid_primary_key_and_timestamps(table) -> None:
    assert [c.name for c in table.primary_key.columns] == ["id"]
    assert isinstance(table.c.id.type, Uuid)
    assert table.c.id.server_default is not None
    for col in ("created_at", "updated_at"):
        assert isinstance(table.c[col].type, DateTime)
        assert table.c[col].type.timezone is True
        assert table.c[col].nullable is False


@pytest.mark.parametrize("table", TABLES, ids=lambda t: t.name)
def test_every_foreign_key_is_indexed(table) -> None:
    """Unindexed FKs make joins and ON DELETE CASCADE slow. The FK column must lead an index
    or a unique constraint."""
    leading_cols = {idx.columns[0].name for idx in table.indexes}
    leading_cols |= {
        list(uc.columns)[0].name for uc in table.constraints if isinstance(uc, UniqueConstraint)
    }
    leading_cols |= {c.name for c in table.columns if c.unique}
    for fk in (c for c in table.constraints if isinstance(c, ForeignKeyConstraint)):
        assert fk.column_keys[0] in leading_cols, f"{table.name}.{fk.column_keys[0]} not indexed"


@pytest.mark.parametrize("table", TABLES, ids=lambda t: t.name)
def test_every_foreign_key_declares_on_delete(table) -> None:
    for fk in (c for c in table.constraints if isinstance(c, ForeignKeyConstraint)):
        assert fk.ondelete in {"CASCADE", "RESTRICT", "SET NULL"}, fk


def test_user_owned_tables_cascade_from_users() -> None:
    fk = next(iter(Base.metadata.tables["candidate_profiles"].c.user_id.foreign_keys))
    assert fk.column.table.name == "users"
    assert fk.ondelete == "CASCADE"
    assert Base.metadata.tables["candidate_profiles"].c.user_id.nullable is False


def test_enums_store_values_not_member_names() -> None:
    assert str_enum(CareerStage, "career_stage").enums == [s.value for s in CareerStage]


def test_education_level_rank_is_ordered() -> None:
    assert EducationLevel.HIGH_SCHOOL.rank < EducationLevel.BACHELOR.rank
    assert EducationLevel.BACHELOR.rank < EducationLevel.DOCTORATE.rank
