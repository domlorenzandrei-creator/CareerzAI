"""Profile API schemas, plus `CandidateFacts`, the read model the recommendation engine consumes.

Request schemas use `extra="forbid"`: unknown fields (e.g. `user_id`, `profile_id`) are rejected
with 422 instead of being silently ignored.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_validator,
    model_validator,
)

from app.modules.profiles.models import MAX_TARGET_ROLES
from app.modules.skills.schemas import SkillRead
from app.shared.enums import CareerStage, EducationLevel, ProficiencyLevel, WorkMode
from app.shared.facts import CandidateFacts
from app.shared.schema_types import (
    Currency,
    LongText,
    Proficiency,
    SalaryAmount,
    ShortText,
    Years,
)


def clean_target_roles(roles: list[str]) -> list[str]:
    """Trim, drop blanks, de-duplicate case-insensitively (keep first spelling), cap length."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for role in roles:
        role = " ".join(role.split())
        if not role:
            continue
        if len(role) > 100:
            raise ValueError("Each target role must be at most 100 characters")
        if role.lower() not in seen:
            seen.add(role.lower())
            cleaned.append(role)
    if len(cleaned) > MAX_TARGET_ROLES:
        raise ValueError(f"At most {MAX_TARGET_ROLES} target roles are allowed")
    return cleaned


def check_salary_pair(amount: int | None, currency: str | None) -> None:
    if (amount is None) != (currency is None):
        raise ValueError("desired_salary_min and salary_currency must be set together")


# --- profile ---------------------------------------------------------------------------------


class ProfileCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    career_stage: CareerStage
    headline: ShortText = None
    summary: LongText = None
    current_title: ShortText = None
    target_roles: list[str] = Field(default_factory=list, max_length=50)
    years_experience: Years = Decimal("0")
    education_level: EducationLevel | None = None
    field_of_study: ShortText = None
    location: ShortText = None
    preferred_work_mode: WorkMode | None = Field(default=None, description="null = no preference")
    desired_salary_min: SalaryAmount = None
    salary_currency: Currency = None

    _clean_roles = field_validator("target_roles")(clean_target_roles)

    @model_validator(mode="after")
    def _salary_pair(self) -> "ProfileCreate":
        check_salary_pair(self.desired_salary_min, self.salary_currency)
        return self


class ProfileUpdate(BaseModel):
    """Partial update (PATCH): only fields present in the request are changed.

    Send `null` to clear an optional field. Required fields can't be cleared.
    """

    model_config = ConfigDict(extra="forbid")

    career_stage: CareerStage | None = None
    headline: ShortText = None
    summary: LongText = None
    current_title: ShortText = None
    target_roles: list[str] | None = Field(default=None, max_length=50)
    years_experience: Years | None = None
    education_level: EducationLevel | None = None
    field_of_study: ShortText = None
    location: ShortText = None
    preferred_work_mode: WorkMode | None = None
    desired_salary_min: SalaryAmount = None
    salary_currency: Currency = None

    @field_validator("target_roles")
    @classmethod
    def _clean_roles(cls, roles: list[str] | None) -> list[str] | None:
        return None if roles is None else clean_target_roles(roles)

    @model_validator(mode="after")
    def _required_fields_not_null(self) -> "ProfileUpdate":
        for name in ("career_stage", "years_experience", "target_roles"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self

    def changes(self) -> dict[str, Any]:
        return self.model_dump(exclude_unset=True)


class ProfileSkillRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    skill: SkillRead
    proficiency: int
    years_used: float | None
    created_at: datetime
    updated_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def proficiency_label(self) -> str:
        return ProficiencyLevel(self.proficiency).name.lower()


class ProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    career_stage: CareerStage
    headline: str | None
    summary: str | None
    current_title: str | None
    target_roles: list[str]
    years_experience: float
    education_level: EducationLevel | None
    field_of_study: str | None
    location: str | None
    preferred_work_mode: WorkMode | None
    desired_salary_min: int | None
    salary_currency: str | None
    skills: list[ProfileSkillRead]
    created_at: datetime
    updated_at: datetime


# --- profile skills --------------------------------------------------------------------------


class ProfileSkillCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill: str = Field(
        min_length=1,
        max_length=100,
        description="Skill name, slug, or alias from GET /skills (e.g. 'postgres')",
    )
    proficiency: Proficiency = ProficiencyLevel.INTERMEDIATE
    years_used: Years | None = None


class ProfileSkillUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proficiency: Proficiency | None = None
    years_used: Years | None = None

    @model_validator(mode="after")
    def _has_changes(self) -> "ProfileSkillUpdate":
        if not self.model_fields_set:
            raise ValueError("Provide at least one of: proficiency, years_used")
        if "proficiency" in self.model_fields_set and self.proficiency is None:
            raise ValueError("proficiency cannot be null")
        return self

    def changes(self) -> dict[str, Any]:
        return self.model_dump(exclude_unset=True)


# The read model for the recommendation engine lives in app/shared/facts.py (no ORM imports);
# re-exported here for convenience.
__all__ = ["CandidateFacts"]
