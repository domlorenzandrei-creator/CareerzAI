"""Plain, immutable inputs for the recommendation engine. No ORM, no HTTP, no database.

The profiles and jobs modules build these from their own models
(`profiles.service.to_candidate_facts`, `jobs.service.to_job_facts`). The engine only ever sees
these types, so it can be unit-tested with hand-written inputs, and storage can change without
touching scoring code.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field

from app.shared.enums import (
    CareerStage,
    EducationLevel,
    EmploymentType,
    JobCategory,
    SeniorityLevel,
    WorkMode,
)


@dataclass(frozen=True)
class CandidateFacts:
    career_stage: CareerStage
    years_experience: float
    education_level: EducationLevel | None
    field_of_study: str | None
    location: str | None
    preferred_work_mode: WorkMode | None
    desired_salary_min: int | None
    salary_currency: str | None
    current_title: str | None
    target_roles: tuple[str, ...]
    skills: Mapping[str, int] = field(default_factory=dict)  # skill slug -> proficiency 1..5
    text: str = ""  # headline + summary + titles, for semantic similarity (M6)


@dataclass(frozen=True)
class JobFacts:
    id: uuid.UUID
    title: str
    category: JobCategory
    seniority: SeniorityLevel
    employment_type: EmploymentType
    work_mode: WorkMode
    location: str | None
    min_years_experience: float
    min_education_level: EducationLevel | None
    salary_min: int | None
    salary_max: int | None
    salary_currency: str | None
    required_skills: Mapping[str, int | None] = field(default_factory=dict)  # slug -> min level
    nice_to_have_skills: Mapping[str, int | None] = field(default_factory=dict)
    skill_names: Mapping[str, str] = field(default_factory=dict)  # slug -> display name
    text: str = ""  # title + description, for semantic similarity (M6)
