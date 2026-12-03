"""API shapes for career roles and career-fit recommendations (converted from engine results)."""

from collections.abc import Mapping
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.modules.career_paths.catalog import CareerRoleEntry
from app.modules.career_paths.engine import (
    CAREER_SCORING_VERSION,
    DISCLAIMER,
    CareerEvaluation,
    Component,
)
from app.modules.career_paths.semantic import CareerSemanticResult
from app.shared.enums import JobCategory
from app.shared.scores import published_score

SUMMARY_STRENGTHS = 3
SUMMARY_GAPS = 5

RoleSlug = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9\-]*$", max_length=100)]


class RoleFilters(BaseModel):
    q: Annotated[str | None, Field(max_length=100, description="Name, alias or summary")] = None
    category: list[JobCategory] = Field(default_factory=list)
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=1000)


class CareerRecommendationFilters(BaseModel):
    category: list[JobCategory] = Field(default_factory=list)
    limit: int = Field(default=10, ge=1, le=50)
    offset: int = Field(default=0, ge=0, le=1000)


class SkillRef(BaseModel):
    slug: str
    name: str


class CoreSkillRead(SkillRef):
    level: int = Field(description="Proficiency (1–5) typically expected for a first job")
    alternatives: list[SkillRef] = Field(
        default_factory=list, description="Any one of these satisfies the requirement too"
    )


class RoleRef(BaseModel):
    slug: str
    name: str


class LearningStepRead(BaseModel):
    title: str
    detail: str
    skills: list[SkillRef]


def _ref(slug: str, names: Mapping[str, str]) -> SkillRef:
    return SkillRef(slug=slug, name=names.get(slug, slug))


class CareerRoleSummary(BaseModel):
    slug: str
    name: str
    category: JobCategory
    summary: str
    entry_friendly: bool = Field(description="False: usually reached via a related role first")
    core_skills: list[CoreSkillRead]

    @classmethod
    def _base(cls, role: CareerRoleEntry, names: Mapping[str, str]) -> dict:
        return {
            "slug": role.slug,
            "name": role.name,
            "category": role.category,
            "summary": role.summary,
            "entry_friendly": role.entry_friendly,
            "core_skills": [
                CoreSkillRead(
                    slug=c.skill,
                    name=names.get(c.skill, c.skill),
                    level=c.level,
                    alternatives=[_ref(a, names) for a in c.alternatives],
                )
                for c in role.core_skills
            ],
        }

    @classmethod
    def build(cls, role: CareerRoleEntry, names: Mapping[str, str]) -> "CareerRoleSummary":
        return cls(**cls._base(role, names))


class CareerRoleRead(CareerRoleSummary):
    also_known_as: list[str]
    responsibilities: list[str]
    recommended_skills: list[SkillRef]
    entry_skills: list[SkillRef]
    transferable_skills: list[SkillRef]
    related_roles: list[RoleRef]
    stepping_stones: list[RoleRef]
    entry_pathways: list[str]
    learning_steps: list[LearningStepRead]
    certifications: list[str]
    learning_topics: list[str]

    @classmethod
    def build(
        cls,
        role: CareerRoleEntry,
        names: Mapping[str, str],
        role_names: Mapping[str, str] | None = None,
    ) -> "CareerRoleRead":
        role_names = role_names or {}

        def roles(slugs: list[str]) -> list[RoleRef]:
            return [RoleRef(slug=s, name=role_names.get(s, s)) for s in slugs]

        return cls(
            **cls._base(role, names),
            also_known_as=list(role.aliases),
            responsibilities=list(role.responsibilities),
            recommended_skills=[_ref(s, names) for s in role.recommended_skills],
            entry_skills=[_ref(s, names) for s in role.entry_skills],
            transferable_skills=[_ref(s, names) for s in role.transferable_skills],
            related_roles=roles(role.related_roles),
            stepping_stones=roles(role.stepping_stones),
            entry_pathways=list(role.entry_pathways),
            learning_steps=[
                LearningStepRead(
                    title=s.title, detail=s.detail, skills=[_ref(x, names) for x in s.skills]
                )
                for s in role.learning_steps
            ],
            certifications=list(role.certifications),
            learning_topics=list(role.learning_topics),
        )


class RolePage(BaseModel):
    items: list[CareerRoleSummary]
    total: int
    limit: int
    offset: int


# --- recommendations -------------------------------------------------------------------------


class CareerSkillGapRead(BaseModel):
    skill: str = Field(description="Skill slug")
    name: str
    core: bool = Field(description="True: core skill; false: supporting skill")
    entry: bool = Field(description="One of the first skills to learn for this career")
    kind: Literal["missing", "below_level"]
    your_level: int | None
    expected_level: int | None
    alternatives: list[SkillRef] = Field(
        default_factory=list, description="Learning any one of these closes the gap too"
    )


class CareerSemanticRead(BaseModel):
    """Whether semantic similarity took part in career fit. Never contains vectors or text."""

    status: Literal["available", "warming_up", "unavailable", "disabled", "no_profile_text"]
    model: str | None
    detail: str

    @classmethod
    def from_result(cls, result: CareerSemanticResult) -> "CareerSemanticRead":
        return cls(status=result.status, model=result.model, detail=result.detail)


class CareerComponentRead(BaseModel):
    name: str
    label: str
    status: Literal["scored", "unknown"]
    score: float | None = Field(description="0–1; null when there wasn't enough information")
    weight: float = Field(description="Configured weight for your career stage")
    effective_weight: float = Field(description="Weight after re-distributing unknown components")
    contribution: float = Field(description="Points added to the career-fit score")
    reasons: list[str]

    @classmethod
    def from_engine(cls, c: Component) -> "CareerComponentRead":
        return cls(
            name=c.name,
            label=c.label,
            status=c.status,
            score=None if c.score is None else round(c.score, 3),
            weight=round(c.weight, 4),
            effective_weight=round(c.effective_weight, 4),
            contribution=round(c.contribution, 2),
            reasons=list(c.reasons),
        )


class PlanStepRead(BaseModel):
    title: str
    detail: str
    skills: list[SkillRef]
    have: list[str] = Field(description="Slugs of this step's skills already in your profile")
    completed: bool


class SteppingStoneRead(BaseModel):
    slug: str
    name: str
    fit_score: float


class _CareerFitFields(BaseModel):
    fit_score: float = Field(description="0–100: overlap between your profile and this career")
    potential_score: float = Field(description="0–100: fit with your core skill gaps closed")
    fit_level: Literal["strong", "good", "moderate", "low", "unrated"]
    readiness: Literal["ready_now", "building", "early"]
    core_skills_met: int
    core_skills_total: int
    summary: str
    strengths: list[str]
    matched_skills: list[SkillRef]
    skill_gaps: list[CareerSkillGapRead]
    stepping_stone: SteppingStoneRead | None = Field(
        description="A better-fitting related role that is a common way into this career"
    )

    @staticmethod
    def _fields(
        ev: CareerEvaluation,
        names: Mapping[str, str],
        *,
        max_strengths: int | None,
        max_gaps: int | None,
    ) -> dict:
        stone = ev.stepping_stone
        return {
            "fit_score": published_score(ev.fit_score),
            "potential_score": published_score(ev.potential_score),
            "fit_level": ev.fit_level,
            "readiness": ev.readiness,
            "core_skills_met": ev.core_met,
            "core_skills_total": ev.core_total,
            "summary": ev.summary,
            "strengths": list(ev.strengths[:max_strengths]),
            "matched_skills": [_ref(s, names) for s in ev.matched_skills],
            "skill_gaps": [
                CareerSkillGapRead(
                    skill=g.slug,
                    name=names.get(g.slug, g.slug),
                    core=g.core,
                    entry=g.entry,
                    kind=g.kind,
                    your_level=g.your_level,
                    expected_level=g.expected_level,
                    alternatives=[_ref(a, names) for a in g.alternatives],
                )
                for g in ev.skill_gaps[:max_gaps]
            ],
            "stepping_stone": SteppingStoneRead(
                slug=stone.slug, name=stone.name, fit_score=published_score(stone.fit_score)
            )
            if stone
            else None,
        }


class CareerRecommendationSummary(_CareerFitFields):
    role: CareerRoleSummary

    @classmethod
    def build(
        cls, role: CareerRoleSummary, ev: CareerEvaluation, names: Mapping[str, str]
    ) -> "CareerRecommendationSummary":
        return cls(
            role=role,
            **cls._fields(ev, names, max_strengths=SUMMARY_STRENGTHS, max_gaps=SUMMARY_GAPS),
        )


class CareerRecommendationDetail(_CareerFitFields):
    role: CareerRoleRead
    data_completeness: float = Field(description="0–1 share of the scoring that had enough data")
    components: list[CareerComponentRead]
    learning_plan: list[PlanStepRead]
    next_steps: list[str]
    semantic: CareerSemanticRead
    scoring_version: str = CAREER_SCORING_VERSION
    disclaimer: str = DISCLAIMER

    @classmethod
    def build(
        cls,
        role: CareerRoleRead,
        ev: CareerEvaluation,
        names: Mapping[str, str],
        semantic: CareerSemanticRead,
    ) -> "CareerRecommendationDetail":
        return cls(
            role=role,
            semantic=semantic,
            **cls._fields(ev, names, max_strengths=None, max_gaps=None),
            data_completeness=round(ev.data_completeness, 3),
            components=[CareerComponentRead.from_engine(c) for c in ev.components],
            learning_plan=[
                PlanStepRead(
                    title=s.title,
                    detail=s.detail,
                    skills=[_ref(x, names) for x in s.skills],
                    have=list(s.have),
                    completed=s.completed,
                )
                for s in ev.learning_plan
            ],
            next_steps=list(ev.next_steps),
        )


class CareerRecommendationPage(BaseModel):
    items: list[CareerRecommendationSummary]
    total: int
    limit: int
    offset: int
    evaluated: int = Field(description="Career roles evaluated")
    data_completeness: float = Field(
        description="0–1 share of the scoring weight your profile could fill"
    )
    semantic: CareerSemanticRead
    scoring_version: str = CAREER_SCORING_VERSION
    disclaimer: str = DISCLAIMER
