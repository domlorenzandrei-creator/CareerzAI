"""Career-fit scoring: pure Python, deterministic, no database/ORM/HTTP/pydantic imports.

How a career role is scored for a candidate (all components are 0..1, or None = unknown):

- core_skills         average credit over the role's core skills (held at the expected level = 1,
                      held below it = your level / expected level, missing = 0)
- recommended_skills  share of the role's supporting skills you have
- interest            your target roles: this role (1.0), a common route into one of them (0.6),
                      a related role (0.5), something else (0.0)
- education           field of study typical for the role (1.0) or not (0.4: never a blocker)
- experience          current job title: this role (1.0), a related one (0.7); experienced
                      professionals in an unrelated role get 0.3, everyone else "unknown"
- transferable        skills from other fields that carry over (mostly for career shifters)

Unknown components are excluded and their weight is shared out over the known ones, so missing
profile information never counts as a zero. `potential_score` re-scores with every core skill
gap closed. Nothing here is a trained model or a hiring prediction.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Literal

from app.shared.enums import CareerStage
from app.shared.facts import CandidateFacts

CAREER_SCORING_VERSION = "career-v1"

DISCLAIMER = (
    "Career-fit scores show how much your current profile overlaps with what this career "
    "typically asks for, using transparent rules. They are a planning aid, not a prediction or "
    "probability of being hired, and no machine-learning model was trained to produce them."
)

COMPONENT_LABELS: Mapping[str, str] = {
    "core_skills": "Core skills",
    "recommended_skills": "Supporting skills",
    "interest": "Your direction",
    "education": "Field of study",
    "experience": "Related experience",
    "transferable": "Transferable skills",
}

S = CareerStage
_WEIGHT_TABLE = {
    #                      student fresh  shifter experienced
    "core_skills":         (0.40,   0.40,  0.35,   0.35),
    "recommended_skills":  (0.10,   0.10,  0.10,   0.15),
    "interest":            (0.25,   0.25,  0.25,   0.15),
    "education":           (0.25,   0.20,  0.05,   0.05),
    "experience":          (0.00,   0.05,  0.05,   0.25),
    "transferable":        (0.00,   0.00,  0.20,   0.05),
}  # fmt: skip
_STAGES = (S.STUDENT, S.FRESH_GRADUATE, S.CAREER_SHIFTER, S.EXPERIENCED)
WEIGHTS: Mapping[CareerStage, Mapping[str, float]] = {
    stage: {name: row[i] for name, row in _WEIGHT_TABLE.items()} for i, stage in enumerate(_STAGES)
}
"""Why weights differ by stage:
- Students / fresh graduates: core skills, direction and field of study; nobody expects job history.
- Career shifters: transferable skills and direction matter; their old degree matters little.
- Experienced: depth of skills and directly related experience carry real signal.
"""

FIT_LEVELS = ((75.0, "strong"), (55.0, "good"), (35.0, "moderate"), (0.0, "low"))
READY_SHARE = 0.75  # share of core skills at the expected level for "ready_now"
BUILDING_SHARE = 0.4
TRANSFERABLE_FOR_FULL_CREDIT = 3
MIN_HINT_WEIGHT = 0.1  # only suggest filling in profile data that carries real weight
JUNIOR_STAGES = frozenset({S.STUDENT, S.FRESH_GRADUATE, S.CAREER_SHIFTER})

# Common Philippine degree abbreviations (as typed in profiles or found on resumes).
_FIELD_ABBREVIATIONS = {
    "bsit": "information technology",
    "bscs": "computer science",
    "bsis": "information systems",
    "bsce": "computer engineering",
    "bscpe": "computer engineering",
    "bsece": "electronics engineering",
    "bsa": "accountancy",
    "bsba": "business administration",
}

FitLevel = Literal["strong", "good", "moderate", "low", "unrated"]
Readiness = Literal["ready_now", "building", "early"]


# --- inputs ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class RoleSkill:
    slug: str
    level: int  # proficiency typically expected for a first job in the role


@dataclass(frozen=True)
class LearningStep:
    title: str
    skills: tuple[str, ...]
    detail: str


@dataclass(frozen=True)
class RoleFacts:
    slug: str
    name: str
    category: str
    aliases: tuple[str, ...]
    core_skills: tuple[RoleSkill, ...]
    recommended_skills: tuple[str, ...]
    entry_skills: tuple[str, ...]
    transferable_skills: tuple[str, ...]
    field_keywords: tuple[str, ...]
    entry_friendly: bool
    related_roles: tuple[str, ...]
    stepping_stones: tuple[str, ...]
    learning_steps: tuple[LearningStep, ...]


@dataclass(frozen=True)
class CareerContext:
    """Facts computed once per candidate for the whole catalogue."""

    target_slugs: Mapping[str, str]  # role slug -> the target-role text that matched it
    title_slugs: frozenset[str]  # roles the current title matches
    stepping_into: Mapping[str, tuple[str, ...]]  # role slug -> targets it is a route into
    role_names: Mapping[str, str]
    skill_names: Mapping[str, str]

    def skill(self, slug: str) -> str:
        return self.skill_names.get(slug, slug)


# --- outputs ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Component:
    name: str
    label: str
    score: float | None
    weight: float
    effective_weight: float
    contribution: float  # points (0..100) added to the fit score
    reasons: tuple[str, ...]

    @property
    def status(self) -> Literal["scored", "unknown"]:
        return "scored" if self.score is not None else "unknown"


@dataclass(frozen=True)
class CareerSkillGap:
    slug: str
    core: bool  # False = supporting (recommended) skill
    entry: bool  # one of the first skills to learn for this role
    kind: Literal["missing", "below_level"]
    your_level: int | None
    expected_level: int | None


@dataclass(frozen=True)
class PlanStep:
    title: str
    detail: str
    skills: tuple[str, ...]
    have: tuple[str, ...]  # skills of this step already in the profile
    completed: bool


@dataclass(frozen=True)
class SteppingStone:
    slug: str
    name: str
    fit_score: float


@dataclass(frozen=True)
class CareerEvaluation:
    role_slug: str
    fit_score: float  # 0..100
    potential_score: float  # 0..100, with core skill gaps closed
    fit_level: FitLevel
    readiness: Readiness
    data_completeness: float  # 0..1 share of the weight that had data
    components: tuple[Component, ...]
    matched_skills: tuple[str, ...]  # slugs of core + supporting skills you have
    core_met: int
    core_total: int
    strengths: tuple[str, ...]
    skill_gaps: tuple[CareerSkillGap, ...]
    learning_plan: tuple[PlanStep, ...]
    next_steps: tuple[str, ...]
    summary: str
    stepping_stone: SteppingStone | None = None


# --- text matching ---------------------------------------------------------------------------


def normalize(text: str) -> str:
    """'Sr. Back-End Developer (Python)' -> 'sr back end developer python'."""
    return " ".join(re.sub(r"[^a-z0-9+#]+", " ", text.lower()).split())


def _phrases(role: RoleFacts) -> list[str]:
    return [normalize(p) for p in (role.name, *role.aliases) if normalize(p)]


def _matches(text: str, role: RoleFacts) -> bool:
    padded = f" {normalize(text)} "
    return any(f" {p} " in padded for p in _phrases(role))


def build_context(
    candidate: CandidateFacts, roles: Iterable[RoleFacts], skill_names: Mapping[str, str]
) -> CareerContext:
    roles = list(roles)
    targets: dict[str, str] = {}
    for target in candidate.target_roles:
        for role in roles:
            if role.slug not in targets and _matches(target, role):
                targets[role.slug] = target
    titles = frozenset(
        r.slug for r in roles if candidate.current_title and _matches(candidate.current_title, r)
    )
    stepping: dict[str, list[str]] = {}
    for role in roles:
        if role.slug in targets:
            for stone in role.stepping_stones:
                stepping.setdefault(stone, []).append(role.slug)
    return CareerContext(
        target_slugs=targets,
        title_slugs=titles,
        stepping_into={k: tuple(v) for k, v in stepping.items()},
        role_names={r.slug: r.name for r in roles},
        skill_names=dict(skill_names),
    )


def _field_text(field: str) -> str:
    text = normalize(field)
    for abbr, full in _FIELD_ABBREVIATIONS.items():
        text = re.sub(rf"\b{abbr}\b", full, text)
    return text


# --- components ------------------------------------------------------------------------------

Raw = tuple[float | None, tuple[str, ...]]


def _names(ctx: CareerContext, slugs: Iterable[str]) -> str:
    return ", ".join(ctx.skill(s) for s in slugs)


def _core_skills(c: CandidateFacts, role: RoleFacts, ctx: CareerContext) -> Raw:
    if not c.skills:
        return None, ("No skills in your profile yet.",)
    credits, met, below, missing = [], [], [], []
    for rs in role.core_skills:
        have = c.skills.get(rs.slug)
        if have is None:
            credits.append(0.0)
            missing.append(rs.slug)
        elif have >= rs.level:
            credits.append(1.0)
            met.append(rs.slug)
        else:
            credits.append(have / rs.level)
            below.append(rs.slug)
    reasons = [f"You have {len(met) + len(below)} of {len(role.core_skills)} core skills."]
    if met:
        reasons.append(f"At the typical entry level: {_names(ctx, met)}.")
    if below:
        reasons.append(f"Below the typical entry level: {_names(ctx, below)}.")
    if missing:
        reasons.append(f"Not in your profile yet: {_names(ctx, missing)}.")
    return sum(credits) / len(credits), tuple(reasons)


def _recommended(c: CandidateFacts, role: RoleFacts, ctx: CareerContext) -> Raw:
    if not c.skills or not role.recommended_skills:
        return None, ("No skills in your profile yet.",) if not c.skills else ()
    held = [s for s in role.recommended_skills if s in c.skills]
    score = len(held) / len(role.recommended_skills)
    if held:
        return score, (f"Supporting skills you have: {_names(ctx, held)}.",)
    return score, ("None of the supporting skills for this career are in your profile yet.",)


def _interest(c: CandidateFacts, role: RoleFacts, ctx: CareerContext) -> Raw:
    if not c.target_roles:
        return None, ("No target roles set.",)
    if not ctx.target_slugs:
        return None, ("Your target roles don't match a career in this catalogue yet.",)
    if role.slug in ctx.target_slugs:
        return 1.0, (f"Matches your target role '{ctx.target_slugs[role.slug]}'.",)
    if role.slug in ctx.stepping_into:
        names = ", ".join(ctx.role_names[t] for t in ctx.stepping_into[role.slug])
        return 0.6, (f"A common route into your target career ({names}).",)
    related = [t for t in role.related_roles if t in ctx.target_slugs]
    if related:
        return 0.5, (f"Related to your target career ({ctx.role_names[related[0]]}).",)
    return 0.0, ("Not one of your target roles.",)


def _education(c: CandidateFacts, role: RoleFacts, ctx: CareerContext) -> Raw:
    if not c.field_of_study:
        return None, ("No field of study set.",)
    text = _field_text(c.field_of_study)
    if any(normalize(k) in text for k in role.field_keywords):
        return 1.0, (f"Your field of study ({c.field_of_study}) is a common route into it.",)
    return 0.4, (
        f"Your field of study ({c.field_of_study}) isn't a typical route; skills and projects "
        "can make up for that.",
    )


def _experience(c: CandidateFacts, role: RoleFacts, ctx: CareerContext) -> Raw:
    if not c.current_title:
        return None, ("No current job title set.",)
    years = f" ({c.years_experience:g} years of experience)" if c.years_experience else ""
    if role.slug in ctx.title_slugs:
        return 1.0, (f"You already work in this area as '{c.current_title}'{years}.",)
    if any(slug in ctx.title_slugs for slug in role.related_roles):
        return 0.7, (f"Your current role '{c.current_title}' is closely related.",)
    if c.career_stage == S.EXPERIENCED:
        return 0.3, (f"Your current role '{c.current_title}' is in a different area.",)
    return None, (f"Your current role '{c.current_title}' isn't directly related.",)


def _transferable(c: CandidateFacts, role: RoleFacts, ctx: CareerContext) -> Raw:
    if not c.skills or not role.transferable_skills:
        return None, ()
    held = [s for s in role.transferable_skills if s in c.skills]
    score = min(1.0, len(held) / min(TRANSFERABLE_FOR_FULL_CREDIT, len(role.transferable_skills)))
    if held:
        return score, (f"Skills that carry over: {_names(ctx, held)}.",)
    return score, ("No transferable skills for this career in your profile yet.",)


COMPONENTS = {
    "core_skills": _core_skills,
    "recommended_skills": _recommended,
    "interest": _interest,
    "education": _education,
    "experience": _experience,
    "transferable": _transferable,
}


def _score(
    candidate: CandidateFacts, role: RoleFacts, ctx: CareerContext
) -> tuple[float, float, tuple[Component, ...]]:
    weights = WEIGHTS[candidate.career_stage]
    raw = {name: fn(candidate, role, ctx) for name, fn in COMPONENTS.items()}
    known = sum(weights[n] for n, (score, _) in raw.items() if score is not None)
    components = []
    for name, (score, reasons) in raw.items():
        eff = weights[name] / known if (score is not None and known > 0) else 0.0
        contribution = 100 * score * eff if score is not None else 0.0
        components.append(
            Component(
                name, COMPONENT_LABELS[name], score, weights[name], eff, contribution, reasons
            )
        )
    total = sum(c.contribution for c in components)
    return min(100.0, total), known, tuple(components)


# --- evaluation ------------------------------------------------------------------------------


def _level(score: float) -> FitLevel:
    return next(label for threshold, label in FIT_LEVELS if score >= threshold)  # type: ignore[return-value]


def _gaps(candidate: CandidateFacts, role: RoleFacts) -> tuple[CareerSkillGap, ...]:
    entry = set(role.entry_skills)
    core = []
    for rs in role.core_skills:
        have = candidate.skills.get(rs.slug)
        if have is None or have < rs.level:
            kind = "missing" if have is None else "below_level"
            core.append(CareerSkillGap(rs.slug, True, rs.slug in entry, kind, have, rs.level))
    core.sort(key=lambda g: (not g.entry, role.entry_skills.index(g.slug) if g.entry else 0))
    supporting = [
        CareerSkillGap(s, False, False, "missing", None, None)
        for s in role.recommended_skills
        if s not in candidate.skills
    ]
    return tuple(core + supporting)


def _plan(candidate: CandidateFacts, role: RoleFacts) -> tuple[PlanStep, ...]:
    levels = {rs.slug: rs.level for rs in role.core_skills}
    steps = []
    for step in role.learning_steps:
        have = tuple(s for s in step.skills if candidate.skills.get(s, 0) >= levels.get(s, 1))
        core_in_step = [s for s in step.skills if s in levels]
        done = bool(have) and all(s in have for s in core_in_step)
        steps.append(PlanStep(step.title, step.detail, step.skills, have, done))
    return tuple(steps)


def _gap_names(ctx: CareerContext, gaps: Iterable[CareerSkillGap]) -> str:
    return ", ".join(
        f"{ctx.skill(g.slug)} (level {g.your_level} → {g.expected_level})"
        if g.kind == "below_level"
        else ctx.skill(g.slug)
        for g in gaps
    )


def _strengths(
    candidate: CandidateFacts, role: RoleFacts, ctx: CareerContext, comps: tuple[Component, ...]
) -> tuple[str, ...]:
    by_name = {c.name: c for c in comps}
    out = []
    met = [rs.slug for rs in role.core_skills if candidate.skills.get(rs.slug, 0) >= rs.level]
    if met:
        out.append(
            f"You meet the typical entry level in {len(met)} core skills: {_names(ctx, met)}."
        )
    for name, threshold in (("interest", 0.5), ("experience", 0.7), ("education", 1.0)):
        comp = by_name[name]
        if comp.score is not None and comp.score >= threshold and comp.reasons:
            out.append(comp.reasons[0])
    held = [s for s in role.recommended_skills if s in candidate.skills]
    if len(held) >= 2:
        out.append(f"You also have supporting skills: {_names(ctx, held)}.")
    transferable = by_name["transferable"]
    if transferable.score and transferable.weight > 0:
        out.append(transferable.reasons[0])
    return tuple(out)


def _readiness(core_met: int, core_total: int) -> Readiness:
    share = core_met / core_total if core_total else 0.0
    if share >= READY_SHARE:
        return "ready_now"
    return "building" if share >= BUILDING_SHARE else "early"


def _next_steps(
    candidate: CandidateFacts,
    role: RoleFacts,
    ctx: CareerContext,
    readiness: Readiness,
    gaps: tuple[CareerSkillGap, ...],
    plan: tuple[PlanStep, ...],
    comps: tuple[Component, ...],
) -> tuple[str, ...]:
    out = []
    entry_gaps = [g for g in gaps if g.entry]
    if entry_gaps:
        out.append(f"Build your foundation first: {_gap_names(ctx, entry_gaps)}.")
    mentioned = {g.slug for g in entry_gaps}
    upcoming = next((step for step in plan if not step.completed), None)
    if upcoming:
        todo = [s for s in upcoming.skills if s not in upcoming.have]
        focus = f" Focus on {_names(ctx, todo)}." if todo else ""
        out.append(f"Next learning step: {upcoming.title}.{focus}")
        mentioned |= set(todo)
    core_gaps = [g.slug for g in gaps if g.core and g.slug not in mentioned]
    if core_gaps:
        out.append(f"Then close the remaining core gaps: {_names(ctx, core_gaps)}.")
    if not role.entry_friendly and candidate.career_stage in JUNIOR_STAGES:
        stones = ", ".join(ctx.role_names[s] for s in role.stepping_stones if s in ctx.role_names)
        if stones:
            out.append(
                f"This career is usually reached after experience in a related role, such as "
                f"{stones}."
            )
    if readiness == "ready_now":
        level = "" if candidate.career_stage == S.EXPERIENCED else "entry-level "
        out.append(
            f"Compare your profile with {level}listings in this field and keep a project that "
            "shows these skills."
        )
    unknown = [c.label.lower() for c in comps if c.score is None and c.weight >= MIN_HINT_WEIGHT]
    if unknown:
        out.append(
            f"Add more to your profile for a fuller picture (missing: {', '.join(unknown)})."
        )
    return tuple(out)


def _summary(
    role: RoleFacts,
    score: float,
    level: FitLevel,
    readiness: Readiness,
    gaps: tuple[CareerSkillGap, ...],
    ctx: CareerContext,
    known: float,
) -> str:
    if known == 0:
        return (
            f"Not enough information to assess {role.name} yet: add skills, target roles or "
            "your field of study."
        )
    head = f"{level.capitalize()} fit ({score:.0f}/100) for {role.name}."
    core_gaps = [g.slug for g in gaps if g.core]
    if readiness == "ready_now":
        return f"{head} You meet most core skills at the typical entry level."
    if readiness == "building":
        return f"{head} {len(core_gaps)} core skills to build: {_names(ctx, core_gaps)}."
    return f"{head} Start with the foundations: {_names(ctx, core_gaps[:3])}."


def evaluate(candidate: CandidateFacts, role: RoleFacts, ctx: CareerContext) -> CareerEvaluation:
    score, known, comps = _score(candidate, role, ctx)
    closed = dict(candidate.skills) | {
        rs.slug: max(candidate.skills.get(rs.slug, 0), rs.level) for rs in role.core_skills
    }
    potential, _, _ = _score(replace(candidate, skills=closed), role, ctx)
    core_met = sum(1 for rs in role.core_skills if candidate.skills.get(rs.slug, 0) >= rs.level)
    readiness = _readiness(core_met, len(role.core_skills))
    gaps = _gaps(candidate, role)
    plan = _plan(candidate, role)
    level: FitLevel = _level(score) if known > 0 else "unrated"
    total_weight = sum(WEIGHTS[candidate.career_stage].values())
    matched = tuple(
        s
        for s in (*(rs.slug for rs in role.core_skills), *role.recommended_skills)
        if s in candidate.skills
    )
    return CareerEvaluation(
        role_slug=role.slug,
        fit_score=score,
        potential_score=max(potential, score),
        fit_level=level,
        readiness=readiness,
        data_completeness=known / total_weight,
        components=comps,
        matched_skills=matched,
        core_met=core_met,
        core_total=len(role.core_skills),
        strengths=_strengths(candidate, role, ctx, comps),
        skill_gaps=gaps,
        learning_plan=plan,
        next_steps=_next_steps(candidate, role, ctx, readiness, gaps, plan, comps),
        summary=_summary(role, score, level, readiness, gaps, ctx, known),
    )


def rank(
    candidate: CandidateFacts, roles: Iterable[RoleFacts], skill_names: Mapping[str, str]
) -> list[tuple[RoleFacts, CareerEvaluation]]:
    """Evaluate every role and order them best fit first (a total, deterministic order).

    A role that is usually reached via another one (`stepping_stones`) gets the best-fitting
    stepping stone attached when that one fits better, as a realistic first move.
    """
    roles = list(roles)
    ctx = build_context(candidate, roles, skill_names)
    evaluated = {role.slug: (role, evaluate(candidate, role, ctx)) for role in roles}
    results = []
    for role, ev in evaluated.values():
        stones = [evaluated[s][1] for s in role.stepping_stones if s in evaluated]
        best = max(stones, key=lambda e: (e.fit_score, e.role_slug), default=None)
        wants_route = not role.entry_friendly or ev.readiness == "early"
        if best is not None and wants_route and best.fit_score > ev.fit_score:
            stone = SteppingStone(best.role_slug, ctx.role_names[best.role_slug], best.fit_score)
            ev = replace(ev, stepping_stone=stone)
        results.append((role, ev))
    results.sort(key=lambda r: (-r[1].fit_score, -r[1].potential_score, r[0].name, r[0].slug))
    return results
