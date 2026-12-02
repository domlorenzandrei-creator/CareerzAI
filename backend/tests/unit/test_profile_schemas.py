"""Profile/skill request validation and the CandidateFacts read model (no database)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.modules.profiles.models import CandidateProfile, ProfileSkill
from app.modules.profiles.schemas import (
    ProfileCreate,
    ProfileSkillCreate,
    ProfileSkillRead,
    ProfileSkillUpdate,
    ProfileUpdate,
    clean_target_roles,
)
from app.modules.profiles.service import to_candidate_facts
from app.modules.skills.models import Skill
from app.shared.enums import CareerStage, EducationLevel, ProficiencyLevel, WorkMode

# --- target roles ----------------------------------------------------------------------------


def test_target_roles_are_trimmed_deduplicated_and_blank_dropped() -> None:
    roles = ["  Backend   Engineer ", "backend engineer", "", "  ", "Data Engineer"]
    assert clean_target_roles(roles) == ["Backend Engineer", "Data Engineer"]


def test_target_roles_limits() -> None:
    with pytest.raises(ValueError, match="At most 10"):
        clean_target_roles([f"Role {i}" for i in range(11)])
    with pytest.raises(ValueError, match="100 characters"):
        clean_target_roles(["x" * 101])
    assert len(clean_target_roles(["Same"] * 30)) == 1  # duplicates don't count toward the cap


# --- ProfileCreate ---------------------------------------------------------------------------


def test_profile_create_normalises_text_and_currency() -> None:
    p = ProfileCreate(
        career_stage="career_shifter",
        headline="  Ex-teacher learning backend  ",
        location="   ",
        desired_salary_min=50000,
        salary_currency=" php ",
    )
    assert p.headline == "Ex-teacher learning backend"
    assert p.location is None
    assert p.salary_currency == "PHP"
    assert p.years_experience == Decimal("0")
    assert p.target_roles == []


@pytest.mark.parametrize(
    "payload",
    [
        {},  # career_stage required
        {"career_stage": "astronaut"},
        {"career_stage": "student", "years_experience": "61"},
        {"career_stage": "student", "years_experience": "-1"},
        {"career_stage": "student", "years_experience": "1.25"},  # one decimal place max
        {"career_stage": "student", "desired_salary_min": 1000},  # currency missing
        {"career_stage": "student", "salary_currency": "USD"},  # amount missing
        {"career_stage": "student", "desired_salary_min": 1, "salary_currency": "US"},
        {"career_stage": "student", "desired_salary_min": -5, "salary_currency": "USD"},
        {"career_stage": "student", "headline": "x" * 201},
        {"career_stage": "student", "summary": "x" * 5001},
        {"career_stage": "student", "education_level": "phd"},
        {"career_stage": "student", "preferred_work_mode": "anywhere"},
        {"career_stage": "student", "user_id": str(uuid.uuid4())},  # extra fields forbidden
    ],
)
def test_profile_create_rejects_invalid(payload: dict) -> None:
    with pytest.raises(ValidationError):
        ProfileCreate(**payload)


# --- ProfileUpdate ---------------------------------------------------------------------------


def test_explicit_nulls_clear_optional_fields() -> None:
    """Regression: max_length/pattern constraints must not crash on null (was a 500)."""
    fields = ("headline", "summary", "current_title", "field_of_study", "location")
    update = ProfileUpdate(
        **dict.fromkeys(fields), desired_salary_min=None, salary_currency=None, education_level=None
    )
    assert all(v is None for v in update.changes().values())
    assert len(update.changes()) == len(fields) + 3


def test_profile_update_reports_only_sent_fields() -> None:
    update = ProfileUpdate(location="Manila", education_level=None)
    assert update.changes() == {"location": "Manila", "education_level": None}


@pytest.mark.parametrize("field", ["career_stage", "years_experience", "target_roles"])
def test_profile_update_cannot_null_required_fields(field: str) -> None:
    with pytest.raises(ValidationError, match="cannot be null"):
        ProfileUpdate(**{field: None})


def test_profile_update_forbids_owner_fields() -> None:
    for field in ("user_id", "owner_id", "id", "profile_id"):
        with pytest.raises(ValidationError):
            ProfileUpdate(**{field: str(uuid.uuid4())})


# --- skill requests --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "payload",
    [
        {"skill": ""},
        {"skill": "x" * 101},
        {"skill": "python", "proficiency": 0},
        {"skill": "python", "proficiency": 6},
        {"skill": "python", "proficiency": "expert"},
        {"skill": "python", "years_used": "-1"},
        {"skill": "python", "skill_id": str(uuid.uuid4()), "profile_id": str(uuid.uuid4())},
    ],
)
def test_profile_skill_create_rejects_invalid(payload: dict) -> None:
    with pytest.raises(ValidationError):
        ProfileSkillCreate(**payload)


def test_profile_skill_create_defaults_to_intermediate() -> None:
    assert ProfileSkillCreate(skill="python").proficiency == ProficiencyLevel.INTERMEDIATE


@pytest.mark.parametrize("payload", [{}, {"proficiency": None}])
def test_profile_skill_update_requires_a_real_change(payload: dict) -> None:
    with pytest.raises(ValidationError):
        ProfileSkillUpdate(**payload)


def test_profile_skill_update_allows_clearing_years() -> None:
    assert ProfileSkillUpdate(years_used=None).changes() == {"years_used": None}


def test_proficiency_label() -> None:
    skill = Skill(id=uuid.uuid4(), name="Go", slug="go", category=None)
    entry = ProfileSkill(id=uuid.uuid4(), skill=skill, proficiency=5, years_used=None)
    entry.created_at = entry.updated_at = datetime.now(UTC)
    assert ProfileSkillRead.model_validate(entry).proficiency_label == "expert"


# --- CandidateFacts --------------------------------------------------------------------------


def test_candidate_facts_snapshot() -> None:
    python = Skill(name="Python", slug="python")
    sql = Skill(name="SQL", slug="sql")
    profile = CandidateProfile(
        career_stage=CareerStage.CAREER_SHIFTER,
        headline="Teacher moving into data",
        current_title="Math Teacher",
        target_roles=["Data Analyst"],
        years_experience=Decimal("6.5"),
        education_level=EducationLevel.BACHELOR,
        preferred_work_mode=WorkMode.REMOTE,
        skills=[ProfileSkill(skill=python, proficiency=2), ProfileSkill(skill=sql, proficiency=4)],
    )
    facts = to_candidate_facts(profile)
    assert facts.skills == {"python": 2, "sql": 4}
    assert facts.years_experience == 6.5
    assert facts.target_roles == ("Data Analyst",)
    assert "Math Teacher" in facts.text and "Data Analyst" in facts.text
    with pytest.raises(AttributeError):
        facts.career_stage = CareerStage.STUDENT  # frozen
