"""Tiny builders for engine inputs, so unit tests read like scenarios."""

import uuid
from dataclasses import replace

from app.shared.enums import (
    CareerStage,
    EducationLevel,
    EmploymentType,
    JobCategory,
    SeniorityLevel,
    WorkMode,
)
from app.shared.facts import CandidateFacts, JobFacts

SKILL_NAMES = {
    "python": "Python",
    "sql": "SQL",
    "postgresql": "PostgreSQL",
    "docker": "Docker",
    "react": "React",
    "fastapi": "FastAPI",
    "redis": "Redis",
}


def candidate(**overrides) -> CandidateFacts:
    base = CandidateFacts(
        career_stage=CareerStage.FRESH_GRADUATE,
        years_experience=0.0,
        education_level=EducationLevel.BACHELOR,
        field_of_study="Computer Science",
        location="Manila, Philippines",
        preferred_work_mode=WorkMode.HYBRID,
        desired_salary_min=None,
        salary_currency=None,
        current_title=None,
        target_roles=("Backend Engineer",),
        skills={"python": 3, "sql": 3, "postgresql": 2},
    )
    if "target_roles" in overrides:
        overrides["target_roles"] = tuple(overrides["target_roles"])
    return replace(base, **overrides)


def job(**overrides) -> JobFacts:
    base = JobFacts(
        id=uuid.UUID(int=1),
        title="Junior Backend Engineer (Python)",
        category=JobCategory.BACKEND,
        seniority=SeniorityLevel.ENTRY,
        employment_type=EmploymentType.FULL_TIME,
        work_mode=WorkMode.HYBRID,
        location="Manila, Philippines",
        min_years_experience=0.0,
        min_education_level=None,
        salary_min=None,
        salary_max=None,
        salary_currency=None,
        required_skills={"python": 2, "sql": 2, "postgresql": 2},
        nice_to_have_skills={"docker": None},
        skill_names=SKILL_NAMES,
    )
    return replace(base, **overrides)
