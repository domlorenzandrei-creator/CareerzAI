"""Engine output types (immutable). The API layer converts these to response schemas."""

import uuid
from dataclasses import dataclass
from typing import Literal

EligibilityStatus = Literal["eligible", "stretch", "ineligible"]

DISCLAIMER = (
    "Scores show how closely your profile matches what this listing asks for, based only on "
    "the information you provided. They are not a prediction or probability of being hired."
)


@dataclass(frozen=True)
class ComponentScore:
    """Raw output of one scoring component. score=None means 'unknown' (not enough info)."""

    name: str
    score: float | None
    reasons: tuple[str, ...]
    # True when the score is full only because the job asks nothing here (e.g. no experience
    # requirement, remote role). Neutral results are never presented as personal strengths.
    neutral: bool = False

    @property
    def known(self) -> bool:
        return self.score is not None


@dataclass(frozen=True)
class WeightedComponent:
    name: str
    label: str
    score: float | None  # 0..1, None if unknown
    weight: float  # configured weight for the candidate's career stage
    effective_weight: float  # after re-distributing the weight of unknown components
    contribution: float  # points (0..100) this component adds to the compatibility score
    reasons: tuple[str, ...]
    neutral: bool = False

    @property
    def status(self) -> Literal["scored", "unknown"]:
        return "scored" if self.score is not None else "unknown"


@dataclass(frozen=True)
class Reason:
    code: str
    message: str


@dataclass(frozen=True)
class Eligibility:
    status: EligibilityStatus
    reasons: tuple[Reason, ...]


@dataclass(frozen=True)
class SkillGap:
    slug: str
    name: str
    required: bool
    kind: Literal["missing", "below_level"]
    your_level: int | None
    expected_level: int | None


@dataclass(frozen=True)
class Compatibility:
    score: float  # 0..100
    components: tuple[WeightedComponent, ...]
    data_completeness: float  # 0..1 share of configured weight that could be scored


@dataclass(frozen=True)
class JobEvaluation:
    job_id: uuid.UUID
    eligibility: Eligibility
    compatibility: Compatibility
    potential: float  # 0..100: compatibility if the listed skill gaps were closed
    match_level: str
    strengths: tuple[str, ...]
    skill_gaps: tuple[SkillGap, ...]
    suggestions: tuple[str, ...]
    summary: str
