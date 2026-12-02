"""Scoring components: each turns (candidate, job) into a 0..1 score plus human-readable reasons.

Rules every component follows:
- Pure and deterministic: same inputs, same output (no clock, no randomness, sorted lists).
- Missing information returns score=None ("unknown"). It is NOT scored as 0; the engine
  re-distributes its weight to the components that could be scored.
- Reasons describe profile fit. They never talk about hiring chances.

To add a component: write a function with the same signature, register it in COMPONENTS, add a
label in config.COMPONENT_LABELS and weights in the config. Values computed outside the engine
(like semantic similarity) arrive through ScoringContext.signals.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from app.modules.recommendations.engine.config import SENIORITY_LEVEL, ScoringConfig
from app.modules.recommendations.engine.results import ComponentScore
from app.modules.recommendations.engine.text import CATEGORY_KEYWORDS, location_parts, role_tokens
from app.shared.enums import CareerStage, WorkMode
from app.shared.facts import CandidateFacts, JobFacts


@dataclass(frozen=True)
class ScoringContext:
    config: ScoringConfig
    # Extra precomputed signals, e.g. {"semantic_similarity": 0.82} in Milestone 6.
    signals: Mapping[str, float] = field(default_factory=dict)


ComponentFn = Callable[[CandidateFacts, JobFacts, ScoringContext], ComponentScore]


# --- shared helpers (also used by eligibility and explanations) -------------------------------


def with_article(phrase: str) -> str:
    """'entry-level' → 'An entry-level'; 'mid-level' → 'A mid-level'."""
    return f"{'An' if phrase[0] in 'aeiou' else 'A'} {phrase}"


def _names(job: JobFacts, slugs) -> str:
    return ", ".join(sorted(job.skill_names.get(s, s) for s in slugs))


def required_coverage(candidate: CandidateFacts, job: JobFacts) -> float | None:
    """Share of required skills the candidate lists; None if either side has no skills."""
    if not candidate.skills or not job.required_skills:
        return None
    return len(job.required_skills.keys() & candidate.skills.keys()) / len(job.required_skills)


def expected_level(job: JobFacts, slug: str, config: ScoringConfig) -> int:
    level = job.required_skills.get(slug) or job.nice_to_have_skills.get(slug)
    return level or config.default_min_proficiency[job.seniority]


def effective_years(candidate: CandidateFacts, job: JobFacts, config: ScoringConfig) -> float:
    """Years that count toward this job's experience requirement.

    - Career shifters: previous-career years count at a reduced rate.
    - Students / fresh graduates / shifters: relevant skills count as project experience, up to
      `project_credit_years`, scaled by required-skill coverage.
    """
    years = candidate.years_experience
    if candidate.career_stage is CareerStage.CAREER_SHIFTER:
        years *= config.career_shifter_experience_factor
    if candidate.career_stage in config.project_credit_stages:
        years += config.project_credit_years * (required_coverage(candidate, job) or 0.0)
    return years


def candidate_level(candidate: CandidateFacts, eff_years: float) -> float:
    """Estimated seniority on the 0 (intern) .. 4 (lead) scale."""
    stage = candidate.career_stage
    if stage is CareerStage.STUDENT:
        return 0.5  # intern and entry roles are both a natural fit
    if stage is CareerStage.FRESH_GRADUATE:
        return 1.0
    if stage is CareerStage.CAREER_SHIFTER:
        return 1.0  # new to the field: entry level, whatever their previous career
    if eff_years < 2:
        return 1.0
    if eff_years < 5:
        return 2.0
    if eff_years < 9:
        return 3.0
    return 4.0


# --- components ------------------------------------------------------------------------------


def score_skills(candidate: CandidateFacts, job: JobFacts, ctx: ScoringContext) -> ComponentScore:
    if not candidate.skills:
        return ComponentScore("skills", None, ("Add skills to your profile to compare coverage.",))
    if not job.required_skills and not job.nice_to_have_skills:
        return ComponentScore("skills", None, ("This listing doesn't name specific skills.",))

    have = candidate.skills.keys()
    reasons = []
    req_cov = 1.0
    if job.required_skills:
        matched = job.required_skills.keys() & have
        missing = job.required_skills.keys() - have
        req_cov = len(matched) / len(job.required_skills)
        reasons.append(
            f"You have {len(matched)} of {len(job.required_skills)} required skills"
            + (f" ({_names(job, matched)})" if matched else "")
            + "."
        )
        if missing:
            reasons.append(f"Missing required: {_names(job, missing)}.")
    if not job.nice_to_have_skills:
        return ComponentScore("skills", req_cov, tuple(reasons))

    nice_matched = job.nice_to_have_skills.keys() & have
    nice_cov = len(nice_matched) / len(job.nice_to_have_skills)
    reasons.append(
        f"{len(nice_matched)} of {len(job.nice_to_have_skills)} nice-to-have skills"
        + (f" ({_names(job, nice_matched)})" if nice_matched else "")
        + "."
    )
    share = ctx.config.nice_to_have_share if job.required_skills else 1.0
    return ComponentScore("skills", (1 - share) * req_cov + share * nice_cov, tuple(reasons))


def score_proficiency(
    candidate: CandidateFacts, job: JobFacts, ctx: ScoringContext
) -> ComponentScore:
    matched = sorted(job.required_skills.keys() & candidate.skills.keys())
    if not matched:
        return ComponentScore(
            "proficiency", None, ("No matching required skills to compare skill levels.",)
        )
    parts, reasons = [], []
    for slug in matched:
        expected = expected_level(job, slug, ctx.config)
        have = candidate.skills[slug]
        parts.append(min(1.0, have / expected))
        if have < expected:
            reasons.append(
                f"{job.skill_names.get(slug, slug)}: you're at level {have}, "
                f"the role expects {expected}."
            )
    at_level = len(matched) - len(reasons)
    reasons.insert(0, f"{at_level} of {len(matched)} matching skills are at the expected level.")
    return ComponentScore("proficiency", sum(parts) / len(parts), tuple(reasons))


def score_experience(
    candidate: CandidateFacts, job: JobFacts, ctx: ScoringContext
) -> ComponentScore:
    required = job.min_years_experience
    if required <= 0:
        return ComponentScore("experience", 1.0, ("No minimum experience required.",), neutral=True)
    eff = effective_years(candidate, job, ctx.config)
    detail = _experience_detail(candidate, eff)
    if eff >= required:
        return ComponentScore(
            "experience", 1.0, (f"Requires {required:g} years; you meet it{detail}.",)
        )
    gap = required - eff
    score = max(0.0, 1.0 - gap / ctx.config.experience_decay_years)
    return ComponentScore(
        "experience",
        score,
        (f"Requires {required:g} years; you have about {eff:.1f}{detail}.",),
    )


def _experience_detail(candidate: CandidateFacts, eff: float) -> str:
    stage = candidate.career_stage
    if stage is CareerStage.CAREER_SHIFTER:
        return " (previous-career years count partly; relevant skills count as project experience)"
    if stage in (CareerStage.STUDENT, CareerStage.FRESH_GRADUATE):
        return " (counting your relevant skills as project experience)"
    return ""


def score_seniority(
    candidate: CandidateFacts, job: JobFacts, ctx: ScoringContext
) -> ComponentScore:
    eff = effective_years(candidate, job, ctx.config)
    diff = SENIORITY_LEVEL[job.seniority] - candidate_level(candidate, eff)
    level = with_article(f"{job.seniority.value}-level")
    if abs(diff) <= 0.5:
        return ComponentScore("seniority", 1.0, (f"{level} role fits your current stage.",))
    if 0.5 < diff <= 1.5:
        return ComponentScore("seniority", 0.7, (f"{level} role is one step up: a stretch.",))
    if diff > 1.5:
        score = 0.3 if diff <= 2.5 else 0.1
        return ComponentScore("seniority", score, (f"{level} role is well above your stage.",))
    if diff >= -1.5:
        return ComponentScore("seniority", 0.8, (f"{level} role is a step below your experience.",))
    return ComponentScore("seniority", 0.3, (f"{level} role is well below your experience.",))


def score_education(
    candidate: CandidateFacts, job: JobFacts, ctx: ScoringContext
) -> ComponentScore:
    required = job.min_education_level
    if required is None:
        return ComponentScore("education", 1.0, ("No minimum education listed.",), neutral=True)
    pretty = required.value.replace("_", " ")
    if candidate.education_level is None:
        return ComponentScore(
            "education", None, (f"Requires {pretty}; add your education level to compare.",)
        )
    if candidate.education_level.rank >= required.rank:
        return ComponentScore("education", 1.0, (f"Meets the {pretty} requirement.",))
    if candidate.career_stage is CareerStage.STUDENT:
        return ComponentScore(
            "education", 0.8, (f"Requires {pretty}; assumed to be in progress as a student.",)
        )
    eff = effective_years(candidate, job, ctx.config)
    if eff >= 4:
        return ComponentScore(
            "education",
            0.7,
            (f"Requires {pretty}; your experience may be accepted as an equivalent.",),
        )
    gap = required.rank - candidate.education_level.rank
    return ComponentScore(
        "education", 0.5 if gap == 1 else 0.25, (f"Requires {pretty}; your level is below it.",)
    )


def score_location(candidate: CandidateFacts, job: JobFacts, ctx: ScoringContext) -> ComponentScore:
    if job.work_mode is WorkMode.REMOTE:
        return ComponentScore(
            "location", 1.0, ("Remote role: your location doesn't matter.",), neutral=True
        )
    if not job.location or not candidate.location:
        why = "Add your location" if not candidate.location else "The listing has no location"
        return ComponentScore("location", None, (f"{why}, so location wasn't compared.",))
    cand, place = location_parts(candidate.location), location_parts(job.location)
    if cand and place and cand[0] == place[0]:
        return ComponentScore("location", 1.0, (f"Same city as the role ({job.location}).",))
    if set(cand) & set(place):
        return ComponentScore(
            "location", 0.6, (f"Same region/country as the role ({job.location}).",)
        )
    return ComponentScore(
        "location",
        0.2,
        (f"The role is {job.work_mode.value} in {job.location}; relocation or travel needed.",),
    )


def score_work_mode(
    candidate: CandidateFacts, job: JobFacts, ctx: ScoringContext
) -> ComponentScore:
    preferred = candidate.preferred_work_mode
    if preferred is None:
        return ComponentScore(
            "work_mode", None, ("No work-mode preference set, so any mode is fine.",)
        )
    score = ctx.config.work_mode_matrix[preferred][job.work_mode]
    if preferred is job.work_mode:
        reason = f"Matches your {preferred.value} preference."
    else:
        reason = f"You prefer {preferred.value}; this role is {job.work_mode.value}."
    return ComponentScore("work_mode", score, (reason,))


def score_role_relevance(
    candidate: CandidateFacts, job: JobFacts, ctx: ScoringContext
) -> ComponentScore:
    roles = list(candidate.target_roles)
    # Experienced people's current title signals direction; a career shifter's does not.
    if candidate.career_stage is CareerStage.EXPERIENCED and candidate.current_title:
        roles.append(candidate.current_title)
    if not roles:
        return ComponentScore(
            "role_relevance", None, ("Add target roles to compare this role with your goals.",)
        )
    title = role_tokens(job.title)
    family = CATEGORY_KEYWORDS[job.category] - title
    best_score, best_role = 0.0, roles[0]
    for role in sorted(roles):
        wanted = role_tokens(role)
        if not wanted:
            continue
        # Title words count fully; words that only match the job family count half.
        score = (len(wanted & title) + 0.5 * len(wanted & family)) / len(wanted)
        if score > best_score:
            best_score, best_role = score, role
    best_score = min(1.0, best_score)
    if best_score >= 0.99:
        reason = f"Matches your target role '{best_role}'."
    elif best_score > 0:
        reason = f"Partly related to your target role '{best_role}'."
    else:
        reason = "Not closely related to your target roles."
    return ComponentScore("role_relevance", best_score, (reason,))


def score_salary(candidate: CandidateFacts, job: JobFacts, ctx: ScoringContext) -> ComponentScore:
    if candidate.desired_salary_min is None:
        return ComponentScore("salary", None, ("No salary expectation set.",))
    top = job.salary_max if job.salary_max is not None else job.salary_min
    if top is None or job.salary_currency is None:
        return ComponentScore("salary", None, ("The listing doesn't state a salary.",))
    if job.salary_currency != candidate.salary_currency:
        return ComponentScore(
            "salary",
            None,
            (
                f"Salary is in {job.salary_currency}, your expectation "
                f"in {candidate.salary_currency}.",
            ),
        )
    wanted = candidate.desired_salary_min
    if wanted == 0 or top >= wanted:
        return ComponentScore("salary", 1.0, ("The listed range reaches your expectation.",))
    ratio = top / wanted
    return ComponentScore(
        "salary",
        max(0.0, (ratio - 0.5) / 0.5),  # 100% of expectation → 1.0, 50% or less → 0
        (f"The range tops out at {ratio:.0%} of your expected monthly salary.",),
    )


def score_semantic(candidate: CandidateFacts, job: JobFacts, ctx: ScoringContext) -> ComponentScore:
    """Meaning-level similarity of profile and listing text, computed OUTSIDE the engine.

    The engine only maps the given cosine similarity to 0..1 and explains it. It never affects
    eligibility. Missing similarity (model unavailable) → unknown, so its weight is shared out.
    """
    similarity = ctx.signals.get("semantic_similarity")
    if similarity is None:
        reason = "Semantic similarity wasn't available, so this score uses the rule-based parts."
        return ComponentScore("semantic", None, (reason,))
    low, high = ctx.config.semantic_low, ctx.config.semantic_high
    score = min(1.0, max(0.0, (similarity - low) / (high - low)))
    if score >= ctx.config.semantic_close:
        phrase = "closely related"
    elif score >= ctx.config.semantic_some:
        phrase = "somewhat related"
    else:
        phrase = "not closely related"
    reason = (
        f"Your profile and this listing are {phrase} in meaning (text similarity {similarity:.2f})."
    )
    return ComponentScore("semantic", score, (reason,))


COMPONENTS: Mapping[str, ComponentFn] = {
    "skills": score_skills,
    "proficiency": score_proficiency,
    "experience": score_experience,
    "seniority": score_seniority,
    "education": score_education,
    "location": score_location,
    "work_mode": score_work_mode,
    "role_relevance": score_role_relevance,
    "salary": score_salary,
    "semantic": score_semantic,
}


def job_level_above(candidate: CandidateFacts, job: JobFacts, config: ScoringConfig) -> float:
    """How many seniority steps the job is above the candidate's estimated level."""
    eff = effective_years(candidate, job, config)
    return SENIORITY_LEVEL[job.seniority] - candidate_level(candidate, eff)
