"""Synthetic sample job dataset: role templates (backend/data/jobs.json) → concrete listings.

Every generated job has source="sample", a stable `source_key` (so seeding is idempotent), and a
description that says it is not a real opening. Company names are fictional. Salaries are MONTHLY.
"""

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from app.modules.jobs import repository
from app.modules.jobs.models import JobSkill
from app.modules.jobs.sample_text import (
    SAMPLE_FOOTER,
    SENIORITY_TEXT,
)
from app.modules.jobs.schemas import JobCreate, JobSkillInput
from app.modules.jobs.service import build_job
from app.shared.enums import (
    EducationLevel,
    EmploymentType,
    JobCategory,
    JobSource,
    SeniorityLevel,
    WorkMode,
)

SEED_FILE = Path(__file__).resolve().parents[3] / "data" / "jobs.json"

# Required-skill depth expected at each level (used later by scoring).
MIN_PROFICIENCY = {
    SeniorityLevel.INTERN: 1,
    SeniorityLevel.ENTRY: 2,
    SeniorityLevel.MID: 3,
    SeniorityLevel.SENIOR: 4,
    SeniorityLevel.LEAD: 4,
}


class SeedVariant(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seniority: SeniorityLevel
    company: str
    location: str | None
    work_mode: WorkMode
    employment_type: EmploymentType = EmploymentType.FULL_TIME
    min_years: Decimal = Decimal("0")
    salary: tuple[int, int, str] | None = Field(default=None, description="[min, max, currency]")
    title: str | None = None


class SeedTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(pattern=r"^[a-z0-9\-]+$")
    category: JobCategory
    title: str
    summary: str
    responsibilities: list[str] = Field(min_length=2)
    required_skills: list[str] = Field(min_length=1)
    nice_to_have_skills: list[str] = Field(default_factory=list)
    min_education_level: EducationLevel | None = None
    variants: list[SeedVariant] = Field(min_length=1)

    @field_validator("variants")
    @classmethod
    def _one_variant_per_seniority(cls, variants: list[SeedVariant]) -> list[SeedVariant]:
        levels = [v.seniority for v in variants]
        if len(levels) != len(set(levels)):
            raise ValueError("each seniority may appear once per template (it forms source_key)")
        return variants


def _title(template: SeedTemplate, variant: SeedVariant) -> str:
    if variant.title:
        return variant.title
    return {
        SeniorityLevel.INTERN: f"{template.title} Intern",
        SeniorityLevel.ENTRY: f"Junior {template.title}",
        SeniorityLevel.MID: template.title,
        SeniorityLevel.SENIOR: f"Senior {template.title}",
        SeniorityLevel.LEAD: f"Lead {template.title}",
    }[variant.seniority]


def expand(template: SeedTemplate) -> list[JobCreate]:
    jobs = []
    for variant in template.variants:
        bullets = "\n".join(f"- {r}" for r in template.responsibilities)
        description = (
            f"{template.summary}\n\nWhat you'll do:\n{bullets}\n\n"
            f"{SENIORITY_TEXT[variant.seniority]}\n\n{SAMPLE_FOOTER}"
        )
        salary_min, salary_max, currency = variant.salary or (None, None, None)
        level = MIN_PROFICIENCY[variant.seniority]
        jobs.append(
            JobCreate(
                title=_title(template, variant),
                company_name=variant.company,
                description=description,
                category=template.category,
                location=variant.location,
                work_mode=variant.work_mode,
                employment_type=variant.employment_type,
                seniority=variant.seniority,
                min_years_experience=variant.min_years,
                min_education_level=template.min_education_level,
                salary_min=salary_min,
                salary_max=salary_max,
                salary_currency=currency,
                source=JobSource.SAMPLE,
                source_key=f"sample:{template.key}:{variant.seniority.value}",
                required_skills=[
                    JobSkillInput(skill=s, min_proficiency=level) for s in template.required_skills
                ],
                nice_to_have_skills=[JobSkillInput(skill=s) for s in template.nice_to_have_skills],
            )
        )
    return jobs


def load_templates(path: Path = SEED_FILE) -> list[SeedTemplate]:
    return [SeedTemplate.model_validate(t) for t in json.loads(path.read_text("utf-8"))]


def load_sample_jobs(path: Path = SEED_FILE) -> list[JobCreate]:
    return [job for template in load_templates(path) for job in expand(template)]


@dataclass
class JobSeedResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0


def _signature(job) -> tuple:
    scalars = tuple(
        getattr(job, f)
        for f in (
            "title", "company_name", "description", "category", "location", "work_mode",
            "employment_type", "seniority", "min_years_experience", "min_education_level",
            "salary_min", "salary_max", "salary_currency", "source", "external_url",
        )
    )  # fmt: skip
    skills = sorted(
        (str(js.skill_id), js.is_required, js.min_proficiency or 0) for js in job.skills
    )
    return scalars, tuple(skills)


def seed_jobs(db: Session, jobs: list[JobCreate]) -> JobSeedResult:
    """Insert new sample jobs and update changed ones, matched by source_key. Never deletes and
    never re-activates a job an admin deactivated."""
    result = JobSeedResult()
    for data in jobs:
        if not data.source_key:
            raise ValueError("seed jobs need a source_key")
        fresh = build_job(db, data)
        existing = repository.get_by_source_key(db, data.source_key)
        if existing is None:
            db.add(fresh)
            result.created += 1
            continue
        if _signature(existing) == _signature(fresh):
            result.unchanged += 1
            continue
        for name, value in data.model_dump(
            exclude={"required_skills", "nice_to_have_skills", "is_active", "source_key"}
        ).items():
            setattr(existing, name, value)
        existing.skills = []
        db.flush()  # delete old rows before inserting replacements (unique job_id+skill_id)
        # Copy rather than move: moving rows between parents mutates `fresh.skills` mid-loop.
        existing.skills.extend(
            JobSkill(
                skill_id=js.skill_id,
                skill=js.skill,
                is_required=js.is_required,
                min_proficiency=js.min_proficiency,
            )
            for js in list(fresh.skills)
        )
        result.updated += 1
    db.commit()
    return result
