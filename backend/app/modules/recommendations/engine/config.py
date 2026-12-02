"""All tunable numbers of the rule-based engine in one place.

Change behaviour by editing DEFAULT_CONFIG (or passing a custom ScoringConfig), never by
editing scoring functions. `ScoringConfig` validates itself, so a typo fails loudly.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from app.shared.enums import CareerStage, SeniorityLevel, WorkMode

SCORING_VERSION = "hybrid-v2"  # rules + semantic similarity (M6)

# Component names, in display order.
COMPONENT_LABELS: Mapping[str, str] = MappingProxyType(
    {
        "skills": "Skill coverage",
        "proficiency": "Skill depth",
        "experience": "Experience",
        "seniority": "Seniority fit",
        "education": "Education",
        "location": "Location",
        "work_mode": "Work mode",
        "role_relevance": "Role relevance",
        "salary": "Salary",
        "semantic": "Semantic similarity",
    }
)

S = CareerStage
_WEIGHT_TABLE = {
    #                  student fresh  shifter experienced
    "skills":         (0.26,   0.26,  0.22,   0.22),
    "proficiency":    (0.08,   0.10,  0.10,   0.14),
    "experience":     (0.04,   0.06,  0.08,   0.16),
    "seniority":      (0.10,   0.10,  0.10,   0.12),
    "education":      (0.14,   0.12,  0.04,   0.04),
    "location":       (0.08,   0.08,  0.08,   0.06),
    "work_mode":      (0.08,   0.08,  0.08,   0.06),
    "role_relevance": (0.08,   0.06,  0.12,   0.06),
    "salary":         (0.04,   0.04,  0.04,   0.06),
    "semantic":       (0.10,   0.10,  0.14,   0.08),
}  # fmt: skip
_STAGE_ORDER = (S.STUDENT, S.FRESH_GRADUATE, S.CAREER_SHIFTER, S.EXPERIENCED)

DEFAULT_WEIGHTS: Mapping[CareerStage, Mapping[str, float]] = {
    stage: {name: row[i] for name, row in _WEIGHT_TABLE.items()}
    for i, stage in enumerate(_STAGE_ORDER)
}
"""Why the weights differ by stage:
- Students/fresh graduates: education and role direction matter more; years of experience barely
  (they're not expected to have any), and skill *coverage* matters more than depth.
- Career shifters: role relevance (where they're heading) and transferable skills dominate;
  formal education in the new field matters little.
- Experienced: depth of skill and years of experience carry real signal.
- Semantic similarity (M6) catches related wording the rules miss; it matters most for career
  shifters, whose transferable background rarely uses the target field's exact vocabulary.
  When it's unavailable its weight is shared out among the other components, like any unknown.
"""

# Seniority levels as numbers for distance calculations.
SENIORITY_LEVEL: Mapping[SeniorityLevel, int] = MappingProxyType(
    {
        SeniorityLevel.INTERN: 0,
        SeniorityLevel.ENTRY: 1,
        SeniorityLevel.MID: 2,
        SeniorityLevel.SENIOR: 3,
        SeniorityLevel.LEAD: 4,
    }
)


def _frozen(d: Mapping) -> Mapping:
    return MappingProxyType(dict(d))


@dataclass(frozen=True)
class ScoringConfig:
    weights: Mapping[CareerStage, Mapping[str, float]] = field(
        default_factory=lambda: DEFAULT_WEIGHTS
    )
    # Share of the skills component that comes from nice-to-have skills (rest: required).
    nice_to_have_share: float = 0.2
    # Expected proficiency for a required skill when the job doesn't state one.
    default_min_proficiency: Mapping[SeniorityLevel, int] = field(
        default_factory=lambda: {
            SeniorityLevel.INTERN: 1,
            SeniorityLevel.ENTRY: 2,
            SeniorityLevel.MID: 3,
            SeniorityLevel.SENIOR: 4,
            SeniorityLevel.LEAD: 4,
        }
    )
    # --- experience ---
    # Shortfall (in effective years) at which the experience score reaches 0.
    experience_decay_years: float = 3.0
    # Juniors' projects/skills count as experience: up to this many years, scaled by how many
    # of the job's required skills they have. This is what keeps a skilled fresh graduate from
    # being "penalised" for having no job history.
    project_credit_years: float = 1.0
    project_credit_stages: frozenset[CareerStage] = frozenset(
        {S.STUDENT, S.FRESH_GRADUATE, S.CAREER_SHIFTER}
    )
    # A career shifter's previous-career years count at this rate toward technical requirements
    # (6 years of teaching ≈ 1.8 years toward a developer role, plus project credit).
    career_shifter_experience_factor: float = 0.3
    # --- hard eligibility rules ---
    # Max allowed shortfall in effective years before a job becomes ineligible.
    experience_tolerance_years: Mapping[CareerStage, float] = field(
        default_factory=lambda: {
            S.STUDENT: 1.0,
            S.FRESH_GRADUATE: 1.0,
            S.CAREER_SHIFTER: 2.0,
            S.EXPERIENCED: 2.0,
        }
    )
    # Highest seniority reachable per stage unless the candidate meets the years requirement.
    max_seniority: Mapping[CareerStage, SeniorityLevel] = field(
        default_factory=lambda: {
            S.STUDENT: SeniorityLevel.ENTRY,
            S.FRESH_GRADUATE: SeniorityLevel.ENTRY,
            S.CAREER_SHIFTER: SeniorityLevel.MID,
            S.EXPERIENCED: SeniorityLevel.LEAD,
        }
    )
    # Internships are usually restricted to people still in (or just out of) school.
    internship_stages: frozenset[CareerStage] = frozenset({S.STUDENT, S.FRESH_GRADUATE})
    # --- preferences ---
    work_mode_matrix: Mapping[WorkMode, Mapping[WorkMode, float]] = field(
        default_factory=lambda: {
            # preferred → offered:  onsite hybrid remote
            WorkMode.ONSITE: {WorkMode.ONSITE: 1.0, WorkMode.HYBRID: 0.8, WorkMode.REMOTE: 0.6},
            WorkMode.HYBRID: {WorkMode.ONSITE: 0.6, WorkMode.HYBRID: 1.0, WorkMode.REMOTE: 0.8},
            WorkMode.REMOTE: {WorkMode.ONSITE: 0.2, WorkMode.HYBRID: 0.6, WorkMode.REMOTE: 1.0},
        }
    )
    # --- presentation ---
    # (minimum score, label), checked top-down. Labels describe profile fit, nothing more.
    match_levels: tuple[tuple[float, str], ...] = (
        (80.0, "strong"),
        (60.0, "good"),
        (40.0, "partial"),
        (0.0, "low"),
    )
    strength_threshold: float = 0.85  # component score counted as a strength
    # --- semantic similarity → 0..1 score (calibrated for all-MiniLM-L6-v2) ---
    # Cosine similarity at/below `low` scores 0, at/above `high` scores 1, linear in between.
    # Measured on the sample catalogue (profile text vs job text): same field 0.65–0.81,
    # adjacent fields 0.55–0.66, unrelated 0.31–0.50. Recalibrate if the model changes.
    semantic_low: float = 0.40
    semantic_high: float = 0.75
    semantic_close: float = 0.70  # score at/above → "closely related"
    semantic_some: float = 0.30  # score at/above → "somewhat related"

    def __post_init__(self) -> None:
        for name in ("weights", "default_min_proficiency", "experience_tolerance_years",
                     "max_seniority", "work_mode_matrix"):  # fmt: skip
            object.__setattr__(self, name, _frozen(getattr(self, name)))
        for stage in CareerStage:
            weights = self.weights.get(stage)
            if weights is None:
                raise ValueError(f"missing weights for career stage {stage}")
            unknown = set(weights) - set(COMPONENT_LABELS)
            if unknown:
                raise ValueError(f"unknown scoring components for {stage}: {sorted(unknown)}")
            if any(w < 0 for w in weights.values()):
                raise ValueError(f"negative weight for {stage}")
            if abs(sum(weights.values()) - 1.0) > 1e-6:
                raise ValueError(
                    f"weights for {stage} must sum to 1.0, got {sum(weights.values())}"
                )
        if not 0 <= self.nice_to_have_share <= 1:
            raise ValueError("nice_to_have_share must be within [0, 1]")
        if not -1 <= self.semantic_low < self.semantic_high <= 1:
            raise ValueError("need -1 <= semantic_low < semantic_high <= 1")
        if self.experience_decay_years <= 0:
            raise ValueError("experience_decay_years must be positive")


DEFAULT_CONFIG = ScoringConfig()
