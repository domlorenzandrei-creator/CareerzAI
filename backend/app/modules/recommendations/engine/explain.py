"""Turn scores into strengths, skill gaps, suggestions and a one-line summary.

Wording rule: describe how the profile matches the listing. Never imply hiring odds.
"""

from app.modules.recommendations.engine.components import expected_level
from app.modules.recommendations.engine.config import ScoringConfig
from app.modules.recommendations.engine.results import (
    Compatibility,
    Eligibility,
    SkillGap,
)
from app.shared.enums import CareerStage
from app.shared.facts import CandidateFacts, JobFacts
from app.shared.scores import whole_score

MAX_STRENGTHS = 4
MAX_SUGGESTIONS = 5

# What to tell the user when a component couldn't be scored for lack of profile data.
_PROFILE_HINTS = {
    "skills": "Add your skills to your profile; skill coverage is the biggest part of the score.",
    "education": "Add your education level so education requirements can be compared.",
    "location": "Add your location so on-site and hybrid roles can be compared.",
    "work_mode": "Set a preferred work mode (onsite, hybrid or remote) to rank roles by it.",
    "role_relevance": "Add target roles so we can tell which jobs match your direction.",
    "salary": "Add a desired salary (with currency) to compare pay ranges.",
}


def match_level(score: float, config: ScoringConfig) -> str:
    for threshold, label in config.match_levels:
        if score >= threshold:
            return label
    return config.match_levels[-1][1]


def skill_gaps(candidate: CandidateFacts, job: JobFacts, config: ScoringConfig) -> list[SkillGap]:
    gaps: list[SkillGap] = []
    for slug in job.required_skills:
        expected = expected_level(job, slug, config)
        have = candidate.skills.get(slug)
        if have is None:
            gaps.append(
                SkillGap(slug, job.skill_names.get(slug, slug), True, "missing", None, expected)
            )
        elif have < expected:
            gaps.append(
                SkillGap(slug, job.skill_names.get(slug, slug), True, "below_level", have, expected)
            )
    for slug in job.nice_to_have_skills:
        if slug not in candidate.skills:
            gaps.append(
                SkillGap(slug, job.skill_names.get(slug, slug), False, "missing", None, None)
            )
    # Required first, missing before below-level, then alphabetical: stable and useful order.
    return sorted(gaps, key=lambda g: (not g.required, g.kind != "missing", g.name.lower()))


def strengths(compat: Compatibility, config: ScoringConfig) -> list[str]:
    good = [
        c
        for c in compat.components
        if c.score is not None and c.score >= config.strength_threshold and not c.neutral
    ]
    good.sort(key=lambda c: (-c.contribution, c.name))
    return [c.reasons[0] for c in good[:MAX_STRENGTHS] if c.reasons]


def suggestions(
    candidate: CandidateFacts,
    job: JobFacts,
    compat: Compatibility,
    gaps: list[SkillGap],
) -> list[str]:
    out: list[str] = []
    missing_required = [g.name for g in gaps if g.required and g.kind == "missing"]
    below = [g for g in gaps if g.required and g.kind == "below_level"]
    missing_nice = [g.name for g in gaps if not g.required]

    if missing_required:
        out.append(f"Learn {_join(missing_required[:3])}: required for this role.")
    for gap in below[:2]:
        out.append(
            f"Deepen your {gap.name} skills: you're at level {gap.your_level}, "
            f"the role expects {gap.expected_level}."
        )
    by_name = {c.name: c for c in compat.components}
    experience = by_name.get("experience")
    if experience and experience.score is not None and experience.score < 1:
        if candidate.career_stage in (CareerStage.STUDENT, CareerStage.FRESH_GRADUATE):
            out.append(
                "Show hands-on work instead of years: portfolio projects, internships or "
                "hackathons using this role's skills."
            )
        elif candidate.career_stage is CareerStage.CAREER_SHIFTER:
            out.append(
                "Highlight transferable experience and projects in the new field to bridge "
                "the experience requirement."
            )
    if missing_nice:
        out.append(f"Bonus: {_join(missing_nice[:3])} would strengthen your fit.")
    for component in compat.components:
        if component.score is None and component.name in _PROFILE_HINTS:
            out.append(_PROFILE_HINTS[component.name])
    return out[:MAX_SUGGESTIONS]


def summary(level: str, score: float, eligibility: Eligibility) -> str:
    head = f"{level.capitalize()} match: {whole_score(score)}/100 compatibility with this listing."
    if eligibility.status == "eligible":
        return f"{head} You meet its stated requirements."
    if eligibility.status == "stretch":
        return f"{head} A stretch: {eligibility.reasons[0].message}"
    return f"{head} Not eligible: {eligibility.reasons[0].message}"


def _join(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]
