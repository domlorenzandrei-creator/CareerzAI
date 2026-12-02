"""Models, relationships, and database constraints against real PostgreSQL.

Each test runs in a rolled-back transaction (see `db_session` in conftest).
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import CandidateProfile, Job, JobSkill, ProfileSkill, Skill, SkillAlias, User
from app.shared.enums import (
    CareerStage,
    EmploymentType,
    JobCategory,
    SeniorityLevel,
    WorkMode,
)

# --- helpers -----------------------------------------------------------------------------


def make_user(email: str = "ada@example.com") -> User:
    return User(email=email, hashed_password="not-a-real-hash")


def make_guest() -> User:
    return User(is_guest=True, expires_at=datetime.now(UTC) + timedelta(hours=24))


def make_skill(name: str = "Python") -> Skill:
    return Skill(name=name, slug=name.lower(), category="programming")


def make_job(**overrides) -> Job:
    fields = dict(
        title="Backend Engineer",
        company_name="Sample Co",
        description="Build APIs.",
        category=JobCategory.BACKEND,
        work_mode=WorkMode.REMOTE,
        employment_type=EmploymentType.FULL_TIME,
        seniority=SeniorityLevel.ENTRY,
    )
    return Job(**(fields | overrides))


def assert_violates(session: Session, constraint: str) -> None:
    """Flush and assert the database rejects it with the named constraint."""
    with pytest.raises(IntegrityError) as exc_info:
        session.flush()
    assert constraint in str(exc_info.value.orig)
    session.rollback()


def count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


# --- users -------------------------------------------------------------------------------


def test_registered_user_defaults(db_session: Session) -> None:
    user = make_user()
    db_session.add(user)
    db_session.flush()
    assert isinstance(user.id, uuid.UUID)
    assert user.is_active is True
    assert user.is_guest is False
    assert user.created_at.tzinfo is not None
    assert user.updated_at.tzinfo is not None


def test_guest_user_is_valid(db_session: Session) -> None:
    db_session.add(make_guest())
    db_session.flush()
    assert count(db_session, User) == 1


def test_email_is_unique(db_session: Session) -> None:
    db_session.add_all([make_user("a@example.com"), make_user("a@example.com")])
    assert_violates(db_session, "uq_users_email")


def test_email_must_be_lowercase(db_session: Session) -> None:
    db_session.add(make_user("Ada@Example.com"))
    assert_violates(db_session, "ck_users_email_lowercase")


@pytest.mark.parametrize(
    "fields",
    [
        {"email": "x@example.com"},  # registered user without password
        {"hashed_password": "h"},  # registered user without email
        {"is_guest": True},  # guest without expiry
        {"is_guest": True, "expires_at": datetime.now(UTC), "email": "g@example.com"},
        {"email": "x@example.com", "hashed_password": "h", "expires_at": datetime.now(UTC)},
    ],
    ids=["no-password", "no-email", "guest-no-expiry", "guest-with-email", "registered-expiring"],
)
def test_user_must_be_either_guest_or_registered(db_session: Session, fields: dict) -> None:
    db_session.add(User(**fields))
    assert_violates(db_session, "ck_users_guest_or_registered")


# --- profiles ----------------------------------------------------------------------------


def test_profile_relationships(db_session: Session) -> None:
    user, python, sql = make_user(), make_skill("Python"), make_skill("SQL")
    user.profile = CandidateProfile(
        career_stage=CareerStage.CAREER_SHIFTER,
        years_experience=Decimal("3.5"),
        skills=[ProfileSkill(skill=python, proficiency=4), ProfileSkill(skill=sql)],
    )
    db_session.add(user)
    db_session.flush()
    db_session.expire_all()

    loaded = db_session.get(User, user.id)
    assert loaded.profile.career_stage is CareerStage.CAREER_SHIFTER
    assert loaded.profile.user is loaded
    assert {ps.skill.name: ps.proficiency for ps in loaded.profile.skills} == {
        "Python": 4,
        "SQL": 3,  # server/ORM default
    }
    # Stored as the enum *value*, as raw SQL sees it:
    raw = db_session.execute(text("SELECT career_stage FROM candidate_profiles")).scalar_one()
    assert raw == "career_shifter"


def test_one_profile_per_user(db_session: Session) -> None:
    user = make_user()
    db_session.add(user)
    db_session.flush()
    db_session.add_all(
        [
            CandidateProfile(user_id=user.id, career_stage=CareerStage.STUDENT),
            CandidateProfile(user_id=user.id, career_stage=CareerStage.STUDENT),
        ]
    )
    assert_violates(db_session, "uq_candidate_profiles_user_id")


def test_profile_requires_existing_user(db_session: Session) -> None:
    db_session.add(CandidateProfile(user_id=uuid.uuid4(), career_stage=CareerStage.STUDENT))
    assert_violates(db_session, "fk_candidate_profiles_user_id_users")


@pytest.mark.parametrize(
    ("fields", "constraint"),
    [
        ({"years_experience": Decimal("-1")}, "ck_candidate_profiles_years_range"),
        ({"years_experience": Decimal("61")}, "ck_candidate_profiles_years_range"),
        ({"desired_salary_min": 50000}, "ck_candidate_profiles_salary_has_currency"),
        (
            {"desired_salary_min": -1, "salary_currency": "USD"},
            "ck_candidate_profiles_salary_non_negative",
        ),
        (
            {"desired_salary_min": 1, "salary_currency": "usd"},
            "ck_candidate_profiles_currency_iso",
        ),
    ],
)
def test_profile_check_constraints(db_session: Session, fields: dict, constraint: str) -> None:
    user = make_user()
    user.profile = CandidateProfile(career_stage=CareerStage.EXPERIENCED, **fields)
    db_session.add(user)
    assert_violates(db_session, constraint)


@pytest.mark.parametrize("proficiency", [0, 6])
def test_profile_skill_proficiency_range(db_session: Session, proficiency: int) -> None:
    user = make_user()
    user.profile = CandidateProfile(
        career_stage=CareerStage.STUDENT,
        skills=[ProfileSkill(skill=make_skill(), proficiency=proficiency)],
    )
    db_session.add(user)
    assert_violates(db_session, "ck_profile_skills_proficiency_range")


def test_profile_skill_unique_per_profile(db_session: Session) -> None:
    python = make_skill()
    user = make_user()
    user.profile = CandidateProfile(
        career_stage=CareerStage.STUDENT,
        skills=[ProfileSkill(skill=python), ProfileSkill(skill=python)],
    )
    db_session.add(user)
    assert_violates(db_session, "uq_profile_skills_profile_id_skill_id")


# --- cascades / restrict -----------------------------------------------------------------


def _user_with_profile_and_skill(db_session: Session) -> User:
    user = make_user()
    user.profile = CandidateProfile(
        career_stage=CareerStage.STUDENT, skills=[ProfileSkill(skill=make_skill())]
    )
    db_session.add(user)
    db_session.flush()
    return user


def test_orm_delete_user_cascades_to_profile_and_profile_skills(db_session: Session) -> None:
    user = _user_with_profile_and_skill(db_session)
    db_session.delete(user)
    db_session.flush()
    assert count(db_session, CandidateProfile) == 0
    assert count(db_session, ProfileSkill) == 0
    assert count(db_session, Skill) == 1  # shared reference data is untouched


def test_sql_delete_user_cascades_at_database_level(db_session: Session) -> None:
    """ON DELETE CASCADE works even without the ORM (e.g. a guest-cleanup SQL job)."""
    user = _user_with_profile_and_skill(db_session)
    db_session.execute(text("DELETE FROM users WHERE id = :id"), {"id": user.id})
    assert db_session.execute(text("SELECT count(*) FROM candidate_profiles")).scalar_one() == 0
    assert db_session.execute(text("SELECT count(*) FROM profile_skills")).scalar_one() == 0


def test_skill_in_use_cannot_be_deleted(db_session: Session) -> None:
    _user_with_profile_and_skill(db_session)
    with pytest.raises(IntegrityError) as exc_info:
        db_session.execute(text("DELETE FROM skills"))
    assert "fk_profile_skills_skill_id_skills" in str(exc_info.value.orig)


def test_deleting_skill_cascades_to_aliases(db_session: Session) -> None:
    skill = make_skill("PostgreSQL")
    skill.aliases = [SkillAlias(alias="postgres"), SkillAlias(alias="psql")]
    db_session.add(skill)
    db_session.flush()
    db_session.execute(text("DELETE FROM skills WHERE id = :id"), {"id": skill.id})
    assert db_session.execute(text("SELECT count(*) FROM skill_aliases")).scalar_one() == 0


# --- skills ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("skill", "constraint"),
    [
        (Skill(name="Go", slug="Go"), "ck_skills_slug_lowercase"),
        (Skill(name="  ", slug="blank"), "ck_skills_name_not_blank"),
    ],
)
def test_skill_check_constraints(db_session: Session, skill: Skill, constraint: str) -> None:
    db_session.add(skill)
    assert_violates(db_session, constraint)


def test_skill_alias_unique_and_lowercase(db_session: Session) -> None:
    skill = make_skill("JavaScript")
    skill.aliases = [SkillAlias(alias="js"), SkillAlias(alias="js")]
    db_session.add(skill)
    assert_violates(db_session, "uq_skill_aliases_alias")

    skill = make_skill("TypeScript")
    skill.aliases = [SkillAlias(alias="TS")]
    db_session.add(skill)
    assert_violates(db_session, "ck_skill_aliases_alias_lowercase")


# --- jobs --------------------------------------------------------------------------------


def test_job_with_required_and_optional_skills(db_session: Session) -> None:
    python, docker = make_skill("Python"), make_skill("Docker")
    job = make_job(
        skills=[
            JobSkill(skill=python, min_proficiency=3),
            JobSkill(skill=docker, is_required=False),
        ]
    )
    db_session.add(job)
    db_session.flush()
    db_session.expire_all()

    loaded = db_session.get(Job, job.id)
    assert loaded.source == "sample"
    assert loaded.is_active is True
    assert loaded.min_years_experience == Decimal("0")
    assert {js.skill.name: js.is_required for js in loaded.skills} == {
        "Python": True,
        "Docker": False,
    }


def test_deleting_job_cascades_to_job_skills(db_session: Session) -> None:
    db_session.add(make_job(skills=[JobSkill(skill=make_skill())]))
    db_session.flush()
    db_session.execute(text("DELETE FROM jobs"))
    assert db_session.execute(text("SELECT count(*) FROM job_skills")).scalar_one() == 0


@pytest.mark.parametrize(
    ("fields", "constraint"),
    [
        ({"salary_min": 900, "salary_max": 100, "salary_currency": "USD"}, "ck_jobs_salary_range"),
        ({"salary_min": 100, "salary_max": 900}, "ck_jobs_salary_has_currency"),
        ({"salary_currency": "USD"}, "ck_jobs_salary_has_currency"),
        ({"salary_min": 1, "salary_currency": "us$"}, "ck_jobs_currency_iso"),
        ({"min_years_experience": Decimal("-1")}, "ck_jobs_min_years_non_negative"),
    ],
)
def test_job_check_constraints(db_session: Session, fields: dict, constraint: str) -> None:
    db_session.add(make_job(**fields))
    assert_violates(db_session, constraint)


def test_job_skill_unique_and_proficiency_range(db_session: Session) -> None:
    python = make_skill()
    db_session.add(make_job(skills=[JobSkill(skill=python), JobSkill(skill=python)]))
    assert_violates(db_session, "uq_job_skills_job_id_skill_id")

    db_session.add(make_job(skills=[JobSkill(skill=make_skill("Rust"), min_proficiency=9)]))
    assert_violates(db_session, "ck_job_skills_min_proficiency_range")


def test_database_rejects_unknown_enum_values(db_session: Session) -> None:
    """The CHECK constraint protects data even from raw SQL that bypasses the ORM."""
    with pytest.raises(IntegrityError) as exc_info:
        db_session.execute(
            text(
                "INSERT INTO jobs (title, company_name, description, category, work_mode, "
                "employment_type, seniority) "
                "VALUES ('t', 'c', 'd', 'backend', 'moon', 'full_time', 'entry')"
            )
        )
    assert "ck_jobs_work_mode" in str(exc_info.value.orig)


def test_server_defaults_apply_to_raw_sql_inserts(db_session: Session) -> None:
    row = db_session.execute(
        text("INSERT INTO skills (name, slug) VALUES ('Rust', 'rust') RETURNING id, created_at")
    ).one()
    assert isinstance(row.id, uuid.UUID)
    assert row.created_at.tzinfo is not None
