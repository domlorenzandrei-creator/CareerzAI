"""Career-fit engine: personas per career stage, unknown-data handling, determinism, wording."""

import ast
import json
import random
import re
from pathlib import Path

import pytest

from app.modules.career_paths import engine
from app.modules.career_paths.catalog import get_role_facts
from app.modules.career_paths.engine import WEIGHTS, build_context, evaluate, rank
from app.shared.enums import CareerStage as S
from tests.factories import candidate

SKILLS_FILE = Path(__file__).resolve().parents[2] / "data" / "skills.json"
NAMES = {s["slug"]: s["name"] for s in json.loads(SKILLS_FILE.read_text(encoding="utf-8"))}
ROLES = get_role_facts()
BY_SLUG = {r.slug: r for r in ROLES}


def top(c, n: int = 3) -> list[str]:
    return [role.slug for role, _ in rank(c, ROLES, NAMES)[:n]]


def ev_for(c, slug: str):
    return next(ev for role, ev in rank(c, ROLES, NAMES) if role.slug == slug)


def comp(ev, name: str):
    return next(c for c in ev.components if c.name == name)


# --- personas --------------------------------------------------------------------------------


def test_fresh_graduate_backend_profile_ranks_backend_first() -> None:
    c = candidate(skills={"python": 3, "sql": 3, "postgresql": 2, "git": 2, "rest-api": 3})
    assert top(c)[0] == "backend-developer"
    ev = ev_for(c, "backend-developer")
    assert ev.readiness == "ready_now"
    assert ev.fit_level in {"strong", "good"}
    assert "Matches your target role 'Backend Engineer'." in ev.strengths


def test_student_with_little_experience_is_not_penalised_for_it() -> None:
    c = candidate(
        career_stage=S.STUDENT,
        years_experience=0,
        current_title=None,
        target_roles=["Data Analyst"],
        field_of_study="BS Statistics",
        skills={"excel": 3, "sql": 2, "statistics": 2},
    )
    assert top(c)[0] == "data-analyst"
    ev = ev_for(c, "data-analyst")
    assert comp(ev, "experience").score is None  # unknown, not zero
    assert comp(ev, "experience").weight == 0
    assert comp(ev, "education").score == 1.0


def test_career_shifter_gets_credit_for_transferable_skills() -> None:
    c = candidate(
        career_stage=S.CAREER_SHIFTER,
        current_title="Call Center Agent",
        field_of_study="Psychology",
        target_roles=["IT Support"],
        skills={"customer-service": 4, "communication": 4, "problem-solving": 3},
    )
    assert top(c)[0] == "it-support-specialist"
    ev = ev_for(c, "it-support-specialist")
    assert comp(ev, "transferable").score == pytest.approx(2 / 3)  # 2 of the 3 needed for full
    assert comp(ev, "transferable").weight == WEIGHTS[S.CAREER_SHIFTER]["transferable"]
    # Their previous, unrelated title is unknown for scoring, not a penalty.
    assert comp(ev, "experience").score is None
    assert any("carry over" in s for s in ev.strengths)


def test_experienced_professional_is_matched_on_current_role() -> None:
    c = candidate(
        career_stage=S.EXPERIENCED,
        current_title="Senior DevOps Engineer",
        years_experience=6,
        target_roles=[],
        skills={
            "linux": 5,
            "docker": 4,
            "kubernetes": 4,
            "aws": 4,
            "ci-cd": 4,
            "git": 4,
            "bash": 4,
        },
    )
    assert top(c, 2) == ["devops-engineer", "cloud-engineer"]
    devops = ev_for(c, "devops-engineer")
    assert comp(devops, "experience").score == 1.0
    assert comp(ev_for(c, "cloud-engineer"), "experience").score == 0.7  # related role
    assert comp(ev_for(c, "data-analyst"), "experience").score == 0.3  # unrelated area


def test_student_aiming_high_gets_a_stepping_stone() -> None:
    c = candidate(
        career_stage=S.STUDENT,
        target_roles=["Machine Learning Engineer"],
        field_of_study="Accountancy",
        skills={"excel": 3, "sql": 3, "data-analysis": 3, "statistics": 2},
    )
    ml = ev_for(c, "machine-learning-engineer")
    assert ml.stepping_stone is not None
    assert ml.stepping_stone.fit_score > ml.fit_score
    assert ml.stepping_stone.slug in BY_SLUG["machine-learning-engineer"].stepping_stones
    assert any("usually reached after experience" in s for s in ml.next_steps)
    # Its stepping stones are recognised as a route into the target.
    ds = ev_for(c, "data-scientist")
    assert comp(ds, "interest").score == 0.6


# --- unknown information is never a penalty ---------------------------------------------------


def test_empty_profile_is_unrated_not_zero() -> None:
    c = candidate(skills={}, target_roles=[], field_of_study=None, current_title=None)
    for _, ev in rank(c, ROLES, NAMES):
        assert ev.fit_level == "unrated"
        assert ev.data_completeness == 0
        assert "Not enough information" in ev.summary
        assert all(x.status == "unknown" for x in ev.components)
    # Deterministic alphabetical order when nothing is known.
    names = [role.name for role, _ in rank(c, ROLES, NAMES)]
    assert names == sorted(names)


def test_adding_missing_information_reweights_instead_of_counting_zero() -> None:
    skills = {"python": 3, "sql": 3, "rest-api": 3, "git": 2, "postgresql": 2}
    without_field = ev_for(candidate(skills=skills, field_of_study=None), "backend-developer")
    assert comp(without_field, "education").status == "unknown"
    assert comp(without_field, "education").contribution == 0
    known = [x for x in without_field.components if x.score is not None]
    assert sum(x.effective_weight for x in known) == pytest.approx(1.0)
    assert sum(x.contribution for x in without_field.components) == pytest.approx(
        without_field.fit_score
    )
    assert without_field.data_completeness < 1


def test_unmatched_target_role_is_unknown_not_negative() -> None:
    c = candidate(target_roles=["Pastry Chef"])
    assert comp(ev_for(c, "backend-developer"), "interest").score is None


# --- skills: overlap, depth, gaps ------------------------------------------------------------


def test_more_core_skills_never_lower_the_score() -> None:
    role = BY_SLUG["data-analyst"]
    skills: dict[str, int] = {}
    previous = -1.0
    for rs in role.core_skills:
        skills[rs.slug] = rs.level
        score = ev_for(candidate(skills=dict(skills)), role.slug).fit_score
        assert score >= previous
        previous = score


def test_below_level_skills_get_partial_credit_and_are_reported() -> None:
    weak = ev_for(candidate(skills={"python": 1, "sql": 3}), "backend-developer")
    strong = ev_for(candidate(skills={"python": 3, "sql": 3}), "backend-developer")
    assert comp(weak, "core_skills").score < comp(strong, "core_skills").score
    gap = next(g for g in weak.skill_gaps if g.slug == "python")
    assert (gap.kind, gap.your_level, gap.expected_level, gap.core) == ("below_level", 1, 3, True)
    assert any("Python (level 1 → 3)" in s for s in weak.next_steps)


def test_gaps_list_entry_skills_first_then_core_then_supporting() -> None:
    ev = ev_for(candidate(skills={"python": 3}), "backend-developer")
    kinds = [(g.entry, g.core) for g in ev.skill_gaps]
    assert kinds == sorted(kinds, key=lambda k: (not k[0], not k[1]))
    entry = [g.slug for g in ev.skill_gaps if g.entry]
    assert entry == [s for s in BY_SLUG["backend-developer"].entry_skills if s != "python"]


def test_potential_closes_core_gaps_and_is_never_below_fit() -> None:
    for stage in S:
        c = candidate(career_stage=stage, skills={"python": 1})
        for _, ev in rank(c, ROLES, NAMES):
            assert ev.potential_score >= ev.fit_score
    ev = ev_for(candidate(skills={"python": 1}), "backend-developer")
    assert ev.potential_score > ev.fit_score


def test_learning_plan_marks_completed_steps() -> None:
    ev = ev_for(candidate(skills={"python": 3, "git": 2}), "backend-developer")
    assert ev.learning_plan[0].completed
    assert ev.learning_plan[0].have == ("python", "git")
    assert not ev.learning_plan[1].completed


# --- matching helpers ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("target", "slug"),
    [
        ("Junior Backend Engineer", "backend-developer"),
        ("Sr. Back-End Developer", "backend-developer"),
        ("SOC Analyst", "cybersecurity-analyst"),
        ("help desk technician", "it-support-specialist"),
        ("ML Engineer", "machine-learning-engineer"),
        ("Full Stack Developer", "full-stack-developer"),
    ],
)
def test_target_roles_match_names_and_aliases(target: str, slug: str) -> None:
    ctx = build_context(candidate(target_roles=[target]), ROLES, NAMES)
    assert slug in ctx.target_slugs


def test_field_of_study_abbreviations_are_understood() -> None:
    c = candidate(field_of_study="BSIT")
    assert comp(ev_for(c, "it-support-specialist"), "education").score == 1.0
    nursing = ev_for(candidate(field_of_study="Nursing"), "it-support-specialist")
    assert comp(nursing, "education").score == 0.4


# --- determinism, configuration, wording, purity ---------------------------------------------


def test_ranking_is_deterministic_regardless_of_input_order() -> None:
    c = candidate()
    expected = [(r.slug, ev.fit_score) for r, ev in rank(c, ROLES, NAMES)]
    shuffled = list(ROLES)
    random.Random(7).shuffle(shuffled)
    assert [(r.slug, ev.fit_score) for r, ev in rank(c, shuffled, NAMES)] == expected
    assert rank(c, ROLES, NAMES) == rank(c, ROLES, NAMES)


def test_weights_sum_to_one_and_cover_every_component() -> None:
    for stage in S:
        assert sum(WEIGHTS[stage].values()) == pytest.approx(1.0)
        assert set(WEIGHTS[stage]) == set(engine.COMPONENTS) == set(engine.COMPONENT_LABELS)


def test_stage_changes_the_weighting() -> None:
    assert WEIGHTS[S.STUDENT]["education"] > WEIGHTS[S.EXPERIENCED]["education"]
    assert WEIGHTS[S.EXPERIENCED]["experience"] > WEIGHTS[S.FRESH_GRADUATE]["experience"]
    assert WEIGHTS[S.CAREER_SHIFTER]["transferable"] > WEIGHTS[S.STUDENT]["transferable"]


FORBIDDEN = re.compile(r"\b(probabilit\w*|chance\w*|likel\w*|odds|guarantee\w*)\b", re.I)


@pytest.mark.parametrize("stage", list(S))
def test_no_text_implies_hiring_probability(stage) -> None:
    profiles = [
        candidate(career_stage=stage),
        candidate(career_stage=stage, skills={}, target_roles=[], field_of_study=None),
        candidate(career_stage=stage, current_title="Teacher", skills={"communication": 4}),
    ]
    for c in profiles:
        for _, ev in rank(c, ROLES, NAMES):
            texts = [ev.summary, *ev.strengths, *ev.next_steps]
            texts += [r for x in ev.components for r in x.reasons]
            for text in texts:
                assert not FORBIDDEN.search(text), text
    assert "not a prediction or probability of being hired" in engine.DISCLAIMER


def test_engine_has_no_database_orm_http_or_pydantic_imports() -> None:
    path = Path(engine.__file__)
    forbidden = ("sqlalchemy", "fastapi", "starlette", "pydantic", "app.core", "app.db")
    for node in ast.walk(ast.parse(path.read_text("utf-8"))):
        if isinstance(node, ast.Import | ast.ImportFrom):
            names = [node.module or ""] if isinstance(node, ast.ImportFrom) else [
                a.name for a in node.names
            ]  # fmt: skip
            for name in names:
                assert not name.startswith(forbidden), name
                assert not name.startswith("app.modules."), name


def test_evaluate_does_not_mutate_inputs() -> None:
    skills = {"python": 1}
    c = candidate(skills=skills)
    evaluate(c, BY_SLUG["backend-developer"], build_context(c, ROLES, NAMES))
    assert skills == {"python": 1} and c.skills == {"python": 1}
