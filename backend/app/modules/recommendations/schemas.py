"""API shapes for recommendations. Converted from engine results (rounded for display)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.jobs.schemas import JobRead, JobSummary
from app.modules.recommendations.engine.results import (
    DISCLAIMER,
    JobEvaluation,
    WeightedComponent,
)
from app.modules.recommendations.models import (
    FeedbackReason,
    FeedbackVerdict,
    RecommendationFeedback,
)
from app.modules.recommendations.semantic import SemanticResult
from app.shared.enums import JobCategory, WorkMode
from app.shared.scores import published_score

SUMMARY_STRENGTHS = 3
SUMMARY_GAPS = 5


class RecommendationFilters(BaseModel):
    limit: int = Field(default=10, ge=1, le=50)
    offset: int = Field(default=0, ge=0, le=2000)
    include_ineligible: bool = Field(
        default=False, description="Also list jobs whose hard requirements you don't meet"
    )
    min_score: Annotated[float, Field(ge=0, le=100)] = 0
    category: list[JobCategory] = Field(default_factory=list)
    work_mode: list[WorkMode] = Field(default_factory=list)
    include_dismissed: bool = Field(
        default=False, description="Also list jobs you marked as not relevant"
    )


# --- feedback --------------------------------------------------------------------------------


class FeedbackWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: FeedbackVerdict
    reason: FeedbackReason | None = Field(
        default=None, description="Optional, only with verdict=not_relevant"
    )

    @model_validator(mode="after")
    def _reason_only_when_not_relevant(self) -> "FeedbackWrite":
        if self.reason is not None and self.verdict != FeedbackVerdict.NOT_RELEVANT:
            raise ValueError("reason is only allowed with verdict 'not_relevant'")
        return self


class FeedbackRead(BaseModel):
    verdict: FeedbackVerdict
    reason: FeedbackReason | None
    updated_at: datetime

    @classmethod
    def from_model(cls, fb: RecommendationFeedback) -> "FeedbackRead":
        return cls(verdict=fb.verdict, reason=fb.reason, updated_at=fb.updated_at)


class SemanticStatusRead(BaseModel):
    """Whether semantic similarity took part in scoring. Never contains vectors or text."""

    status: Literal["available", "warming_up", "unavailable", "disabled", "no_profile_text"]
    model: str | None
    detail: str

    @classmethod
    def from_result(cls, result: SemanticResult) -> "SemanticStatusRead":
        return cls(status=result.status, model=result.model, detail=result.detail)


class ReasonRead(BaseModel):
    code: str
    message: str


class EligibilityRead(BaseModel):
    status: Literal["eligible", "stretch", "ineligible"]
    reasons: list[ReasonRead]


class ComponentRead(BaseModel):
    name: str
    label: str
    status: Literal["scored", "unknown"]
    score: float | None = Field(description="0–1; null when there wasn't enough information")
    weight: float = Field(description="Configured weight for your career stage")
    effective_weight: float = Field(description="Weight after re-distributing unknown components")
    contribution: float = Field(description="Points added to the compatibility score")
    reasons: list[str]

    @classmethod
    def from_engine(cls, c: WeightedComponent) -> "ComponentRead":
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


class SkillGapRead(BaseModel):
    skill: str = Field(description="Skill slug")
    name: str
    required: bool
    kind: Literal["missing", "below_level"]
    your_level: int | None
    expected_level: int | None


class _EvaluationFields(BaseModel):
    eligibility: EligibilityRead
    compatibility_score: float = Field(
        description="0–100: how closely your profile matches this listing's requirements"
    )
    potential_score: float = Field(
        description="0–100: compatibility you could reach by closing the listed skill gaps"
    )
    match_level: Literal["strong", "good", "partial", "low"]
    summary: str
    strengths: list[str]
    skill_gaps: list[SkillGapRead]

    @staticmethod
    def _fields(ev: JobEvaluation, *, max_strengths: int | None, max_gaps: int | None) -> dict:
        return {
            "eligibility": EligibilityRead(
                status=ev.eligibility.status,
                reasons=[
                    ReasonRead(code=r.code, message=r.message) for r in ev.eligibility.reasons
                ],
            ),
            "compatibility_score": published_score(ev.compatibility.score),
            "potential_score": published_score(ev.potential),
            "match_level": ev.match_level,
            "summary": ev.summary,
            "strengths": list(ev.strengths[:max_strengths]),
            "skill_gaps": [
                SkillGapRead(
                    skill=g.slug,
                    name=g.name,
                    required=g.required,
                    kind=g.kind,
                    your_level=g.your_level,
                    expected_level=g.expected_level,
                )
                for g in ev.skill_gaps[:max_gaps]
            ],
        }


class _UserState(BaseModel):
    saved: bool = Field(default=False, description="In your saved jobs")
    feedback: FeedbackRead | None = Field(default=None, description="Your verdict, if any")


class RecommendationSummary(_UserState, _EvaluationFields):
    job: JobSummary

    @classmethod
    def build(
        cls,
        job: JobSummary,
        ev: JobEvaluation,
        *,
        saved: bool = False,
        feedback: FeedbackRead | None = None,
    ) -> "RecommendationSummary":
        return cls(
            job=job,
            saved=saved,
            feedback=feedback,
            **cls._fields(ev, max_strengths=SUMMARY_STRENGTHS, max_gaps=SUMMARY_GAPS),
        )


class RecommendationDetail(_UserState, _EvaluationFields):
    job: JobRead
    data_completeness: float = Field(description="0–1 share of the scoring that had enough data")
    components: list[ComponentRead]
    suggestions: list[str]
    scoring_version: str
    semantic: SemanticStatusRead
    disclaimer: str = DISCLAIMER

    @classmethod
    def build(
        cls,
        job: JobRead,
        ev: JobEvaluation,
        version: str,
        semantic: SemanticStatusRead,
        *,
        saved: bool = False,
        feedback: FeedbackRead | None = None,
    ) -> "RecommendationDetail":
        return cls(
            job=job,
            saved=saved,
            feedback=feedback,
            **cls._fields(ev, max_strengths=None, max_gaps=None),
            data_completeness=round(ev.compatibility.data_completeness, 3),
            components=[ComponentRead.from_engine(c) for c in ev.compatibility.components],
            suggestions=list(ev.suggestions),
            scoring_version=version,
            semantic=semantic,
        )


class RecommendationPage(BaseModel):
    items: list[RecommendationSummary]
    total: int = Field(description="Recommendations matching the filters (before paging)")
    limit: int
    offset: int
    evaluated: int = Field(description="Active jobs evaluated")
    ineligible: int = Field(description="Evaluated jobs whose hard requirements you don't meet")
    dismissed: int = Field(
        default=0, description="Jobs hidden because you marked them as not relevant"
    )
    scoring_version: str
    semantic: SemanticStatusRead
    disclaimer: str = DISCLAIMER
    notice: str | None = Field(default=None, description="Present when sample listings are shown")
