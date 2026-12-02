"""Job catalogue schemas.

Every job response carries `source`, `is_sample` and `listing_notice`, so no client can show a
synthetic listing without being told it is not a real opening. Salary amounts are MONTHLY.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.jobs.models import Job
from app.modules.skills.schemas import SkillRead
from app.shared.enums import (
    EducationLevel,
    EmploymentType,
    JobCategory,
    JobSource,
    SeniorityLevel,
    WorkMode,
)
from app.shared.schema_types import (
    Currency,
    HttpsUrl,
    Proficiency,
    RequiredName,
    SalaryAmount,
    ShortText,
    Years,
    strip,
)

SAMPLE_NOTICE = (
    "Sample listing: synthetic data created for the CareerMatch demo. "
    "This is not a real job opening and cannot be applied to."
)
EXTERNAL_NOTICE = (
    "External listing: details were copied from the original posting. "
    "Verify them with the employer at the linked page before applying."
)
MAX_SKILLS_PER_LIST = 30

Description = Annotated[str, Field(min_length=20, max_length=20_000)]
SourceKey = Annotated[str, Field(max_length=120, pattern=r"^[a-z0-9][a-z0-9:._\-]*$")]


def listing_notice(source: JobSource) -> str:
    return SAMPLE_NOTICE if source == JobSource.SAMPLE else EXTERNAL_NOTICE


# --- shared validation (used by schemas AND by the service on merged PATCH state) -------------


def check_salary(salary_min: int | None, salary_max: int | None, currency: str | None) -> None:
    if (salary_min is None and salary_max is None) != (currency is None):
        raise ValueError("salary_currency is required with a salary, and only with a salary")
    if salary_min is not None and salary_max is not None and salary_min > salary_max:
        raise ValueError("salary_min must not exceed salary_max")


def check_source(source: JobSource, external_url: str | None) -> None:
    if source == JobSource.EXTERNAL and external_url is None:
        raise ValueError("external listings need external_url (the original posting)")
    if source == JobSource.SAMPLE and external_url is not None:
        raise ValueError("sample listings must not have an external_url")


def _check_skill_lists(required: list["JobSkillInput"], nice: list["JobSkillInput"]) -> None:
    names = [" ".join(s.skill.split()).lower() for s in [*required, *nice]]
    if len(names) != len(set(names)):
        raise ValueError("a skill may appear only once across required and nice-to-have skills")


# --- requests --------------------------------------------------------------------------------


class JobSkillInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill: str = Field(min_length=1, max_length=100, description="Skill name, slug, or alias")
    min_proficiency: Proficiency | None = None


class JobCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: RequiredName
    company_name: RequiredName
    description: Description
    category: JobCategory
    location: ShortText = None
    work_mode: WorkMode
    employment_type: EmploymentType
    seniority: SeniorityLevel
    min_years_experience: Years = Decimal("0")
    min_education_level: EducationLevel | None = None
    salary_min: SalaryAmount = None
    salary_max: SalaryAmount = None
    salary_currency: Currency = None
    source: JobSource = JobSource.SAMPLE
    external_url: HttpsUrl | None = None
    source_key: SourceKey | None = None
    is_active: bool = True
    required_skills: list[JobSkillInput] = Field(min_length=1, max_length=MAX_SKILLS_PER_LIST)
    nice_to_have_skills: list[JobSkillInput] = Field(
        default_factory=list, max_length=MAX_SKILLS_PER_LIST
    )

    @model_validator(mode="after")
    def _consistency(self) -> "JobCreate":
        check_salary(self.salary_min, self.salary_max, self.salary_currency)
        check_source(self.source, self.external_url)
        _check_skill_lists(self.required_skills, self.nice_to_have_skills)
        return self


JOB_UPDATE_NOT_NULLABLE = (
    "title",
    "company_name",
    "description",
    "category",
    "work_mode",
    "employment_type",
    "seniority",
    "min_years_experience",
    "source",
    "is_active",
    "required_skills",
    "nice_to_have_skills",
)


class JobUpdate(BaseModel):
    """Partial update. A skills list, if sent, REPLACES that list."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: RequiredName | None = None
    company_name: RequiredName | None = None
    description: Description | None = None
    category: JobCategory | None = None
    location: ShortText = None
    work_mode: WorkMode | None = None
    employment_type: EmploymentType | None = None
    seniority: SeniorityLevel | None = None
    min_years_experience: Years | None = None
    min_education_level: EducationLevel | None = None
    salary_min: SalaryAmount = None
    salary_max: SalaryAmount = None
    salary_currency: Currency = None
    source: JobSource | None = None
    external_url: HttpsUrl | None = None
    is_active: bool | None = None
    required_skills: list[JobSkillInput] | None = Field(
        default=None, min_length=1, max_length=MAX_SKILLS_PER_LIST
    )
    nice_to_have_skills: list[JobSkillInput] | None = Field(
        default=None, max_length=MAX_SKILLS_PER_LIST
    )

    @model_validator(mode="after")
    def _not_null(self) -> "JobUpdate":
        for name in JOB_UPDATE_NOT_NULLABLE:
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        if self.required_skills is not None and self.nice_to_have_skills is not None:
            _check_skill_lists(self.required_skills, self.nice_to_have_skills)
        return self

    def scalar_changes(self) -> dict[str, Any]:
        return self.model_dump(
            exclude_unset=True, exclude={"required_skills", "nice_to_have_skills"}
        )


class JobSort(StrEnum):
    RELEVANCE = "relevance"  # only meaningful with q; otherwise falls back to newest
    NEWEST = "newest"
    OLDEST = "oldest"
    SALARY_HIGH = "salary_high"
    SALARY_LOW = "salary_low"
    TITLE = "title"


class JobFilters(BaseModel):
    """Query parameters for listing jobs.

    List filters accept repeats: ?work_mode=remote&work_mode=hybrid.
    """

    q: Annotated[str | None, Field(max_length=200, description="Full-text search")] = None
    category: list[JobCategory] = Field(default_factory=list)
    work_mode: list[WorkMode] = Field(default_factory=list)
    employment_type: list[EmploymentType] = Field(default_factory=list)
    seniority: list[SeniorityLevel] = Field(default_factory=list)
    skills: list[Annotated[str, Field(max_length=100)]] = Field(
        default_factory=list, max_length=10, description="Jobs must list ALL of these skills"
    )
    location: Annotated[str | None, Field(max_length=100)] = None
    company: Annotated[str | None, Field(max_length=100)] = None
    source: JobSource | None = None
    max_years_experience: Years | None = Field(
        default=None, description="Only jobs requiring at most this many years"
    )
    min_salary: SalaryAmount = Field(
        default=None, description="Monthly; requires currency. Matches jobs paying at least this"
    )
    currency: Currency = None
    sort: JobSort | None = Field(default=None, description="Default: relevance with q, else newest")
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=10_000)

    @model_validator(mode="after")
    def _salary_needs_currency(self) -> "JobFilters":
        if self.min_salary is not None and self.currency is None:
            raise ValueError(
                "min_salary requires currency (salaries aren't comparable across currencies)"
            )
        for name in ("q", "location", "company"):
            setattr(self, name, strip(getattr(self, name)) or None)
        return self


class AdminJobFilters(JobFilters):
    is_active: bool | None = Field(default=None, description="Default: active and inactive")


# --- responses -------------------------------------------------------------------------------


class JobSkillRead(BaseModel):
    skill: SkillRead
    min_proficiency: int | None


class _JobBase(BaseModel):
    id: uuid.UUID
    title: str
    company_name: str
    category: JobCategory
    location: str | None
    work_mode: WorkMode
    employment_type: EmploymentType
    seniority: SeniorityLevel
    min_years_experience: float
    salary_min: int | None
    salary_max: int | None
    salary_currency: str | None
    source: JobSource
    is_sample: bool
    listing_notice: str
    created_at: datetime

    @classmethod
    def _base_fields(cls, job: Job) -> dict[str, Any]:
        return {
            name: getattr(job, name)
            for name in _JobBase.model_fields
            if name not in ("is_sample", "listing_notice")
        } | {"is_sample": job.is_sample, "listing_notice": listing_notice(job.source)}


class JobSummary(_JobBase):
    """List item: no full description, skill names only."""

    description_snippet: str
    required_skills: list[str]
    nice_to_have_skills: list[str]

    @classmethod
    def from_job(cls, job: Job) -> "JobSummary":
        snippet = job.description if len(job.description) <= 240 else job.description[:237] + "..."
        return cls(
            **cls._base_fields(job),
            description_snippet=snippet,
            required_skills=[js.skill.name for js in _sorted(job, required=True)],
            nice_to_have_skills=[js.skill.name for js in _sorted(job, required=False)],
        )


class JobRead(_JobBase):
    description: str
    min_education_level: EducationLevel | None
    external_url: str | None
    required_skills: list[JobSkillRead]
    nice_to_have_skills: list[JobSkillRead]
    updated_at: datetime

    @classmethod
    def from_job(cls, job: Job) -> "JobRead":
        return cls(**cls._detail_fields(job))

    @classmethod
    def _detail_fields(cls, job: Job) -> dict[str, Any]:
        def skills(required: bool) -> list[JobSkillRead]:
            return [
                JobSkillRead(
                    skill=SkillRead.model_validate(js.skill), min_proficiency=js.min_proficiency
                )
                for js in _sorted(job, required=required)
            ]

        return cls._base_fields(job) | {
            "description": job.description,
            "min_education_level": job.min_education_level,
            "external_url": job.external_url,
            "required_skills": skills(True),
            "nice_to_have_skills": skills(False),
            "updated_at": job.updated_at,
        }


class AdminJobRead(JobRead):
    is_active: bool
    source_key: str | None

    @classmethod
    def from_job(cls, job: Job) -> "AdminJobRead":
        return cls(**cls._detail_fields(job), is_active=job.is_active, source_key=job.source_key)


T = TypeVar("T")


class Page(BaseModel, Generic[T]):  # noqa: UP046 (classic Generic form: widest Pydantic support)
    items: list[T]
    total: int
    limit: int
    offset: int
    notice: str | None = Field(
        default=None, description="Present when the page contains sample (synthetic) listings"
    )


def _sorted(job: Job, *, required: bool):
    return sorted(
        (js for js in job.skills if js.is_required == required), key=lambda js: js.skill.name
    )
