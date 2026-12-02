"""Engine entry points: evaluate one job, or rank many, for one candidate.

Pipeline per job:
  1. eligibility  (hard rules)            → eligible / stretch / ineligible + reasons
  2. compatibility (weighted components)  → 0..100, contributions sum to the score
  3. potential    (compatibility again, with the job's skill gaps closed)
  4. explanation  (strengths, skill gaps, suggestions, summary)
"""

from collections.abc import Iterable, Mapping
from dataclasses import replace

from app.modules.recommendations.engine.components import (
    COMPONENTS,
    ScoringContext,
    expected_level,
)
from app.modules.recommendations.engine.config import (
    COMPONENT_LABELS,
    DEFAULT_CONFIG,
    ScoringConfig,
)
from app.modules.recommendations.engine.eligibility import check_eligibility
from app.modules.recommendations.engine.explain import (
    match_level,
    skill_gaps,
    strengths,
    suggestions,
    summary,
)
from app.modules.recommendations.engine.results import (
    Compatibility,
    JobEvaluation,
    WeightedComponent,
)
from app.shared.facts import CandidateFacts, JobFacts

_STATUS_ORDER = {"eligible": 0, "stretch": 0, "ineligible": 1}


def score_compatibility(
    candidate: CandidateFacts, job: JobFacts, ctx: ScoringContext
) -> Compatibility:
    """Weighted average of the components that could be scored.

    Unknown components (score None) are excluded and their weight is shared out among the rest,
    so missing information is neutral, not negative. `data_completeness` reports how much of
    the configured weight was actually scored.
    """
    weights = ctx.config.weights[candidate.career_stage]
    raw = [
        COMPONENTS[name](candidate, job, ctx)
        for name in COMPONENT_LABELS
        if weights.get(name, 0) > 0
    ]
    total_weight = sum(weights[c.name] for c in raw)
    known_weight = sum(weights[c.name] for c in raw if c.score is not None)

    components = []
    for c in raw:
        weight = weights[c.name]
        effective = weight / known_weight if c.score is not None and known_weight else 0.0
        contribution = effective * (c.score or 0.0) * 100
        components.append(
            WeightedComponent(
                name=c.name,
                label=COMPONENT_LABELS[c.name],
                score=c.score,
                weight=weight,
                effective_weight=effective,
                contribution=contribution,
                reasons=c.reasons,
                neutral=c.neutral,
            )
        )
    return Compatibility(
        score=sum(c.contribution for c in components),
        components=tuple(components),
        data_completeness=known_weight / total_weight if total_weight else 0.0,
    )


def _with_gaps_closed(candidate: CandidateFacts, job: JobFacts, config: ScoringConfig):
    skills = dict(candidate.skills)
    for slug in (*job.required_skills, *job.nice_to_have_skills):
        skills[slug] = max(skills.get(slug, 0), expected_level(job, slug, config))
    return replace(candidate, skills=skills)


def evaluate(
    candidate: CandidateFacts,
    job: JobFacts,
    config: ScoringConfig = DEFAULT_CONFIG,
    signals: Mapping[str, float] | None = None,
) -> JobEvaluation:
    ctx = ScoringContext(config=config, signals=signals or {})
    eligibility = check_eligibility(candidate, job, config)
    compat = score_compatibility(candidate, job, ctx)
    upgraded = score_compatibility(_with_gaps_closed(candidate, job, config), job, ctx)
    potential = max(compat.score, upgraded.score)
    level = match_level(compat.score, config)
    gaps = skill_gaps(candidate, job, config)
    return JobEvaluation(
        job_id=job.id,
        eligibility=eligibility,
        compatibility=compat,
        potential=potential,
        match_level=level,
        strengths=tuple(strengths(compat, config)),
        skill_gaps=tuple(gaps),
        suggestions=tuple(suggestions(candidate, job, compat, gaps)),
        summary=summary(level, compat.score, eligibility),
    )


def rank(
    candidate: CandidateFacts,
    jobs: Iterable[JobFacts],
    config: ScoringConfig = DEFAULT_CONFIG,
    *,
    include_ineligible: bool = False,
    signals_by_job: Mapping[object, Mapping[str, float]] | None = None,
) -> list[tuple[JobFacts, JobEvaluation]]:
    """Evaluate and sort: eligible/stretch before ineligible, then compatibility, potential,
    title and id (a total order, so results are fully deterministic)."""
    signals_by_job = signals_by_job or {}
    results = []
    for job in jobs:
        evaluation = evaluate(candidate, job, config, signals_by_job.get(job.id))
        if evaluation.eligibility.status == "ineligible" and not include_ineligible:
            continue
        results.append((job, evaluation))
    results.sort(
        key=lambda pair: (
            _STATUS_ORDER[pair[1].eligibility.status],
            -round(pair[1].compatibility.score, 6),
            -round(pair[1].potential, 6),
            pair[0].title,
            str(pair[0].id),
        )
    )
    return results
