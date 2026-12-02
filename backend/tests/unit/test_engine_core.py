"""Eligibility, aggregation, potential, ranking, context-awareness, wording, config, purity."""

import ast
import re
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

from app.modules.recommendations.engine import (
    DEFAULT_CONFIG,
    DISCLAIMER,
    ScoringConfig,
    evaluate,
    rank,
)
from app.modules.recommendations.engine.config import DEFAULT_WEIGHTS
from app.modules.recommendations.engine.eligibility import check_eligibility
from app.shared.enums import CareerStage as S
from app.shared.enums import EducationLevel as E
from app.shared.enums import EmploymentType, SeniorityLevel
from tests.factories import candidate, job

# --- eligibility -----------------------------------------------------------------------------


def codes(eligibility) -> set[str]:
    return {r.code for r in eligibility.reasons}


def test_eligible_when_requirements_met() -> None:
    e = check_eligibility(candidate(), job(), DEFAULT_CONFIG)
    assert e.status == "eligible"
    assert codes(e) == {"meets_requirements"}


def test_missing_some_required_skills_is_a_stretch_not_ineligible() -> None:
    e = check_eligibility(candidate(skills={"python": 3}), job(), DEFAULT_CONFIG)
    assert e.status == "stretch"
    assert "missing_required_skills" in codes(e)


def test_no_overlap_with_required_skills_is_ineligible() -> None:
    e = check_eligibility(candidate(skills={"react": 4}), job(), DEFAULT_CONFIG)
    assert e.status == "ineligible"
    assert "no_required_skills" in codes(e)


def test_unknown_skills_never_make_a_job_ineligible() -> None:
    e = check_eligibility(candidate(skills={}), job(), DEFAULT_CONFIG)
    assert e.status == "eligible"
    assert "skills_not_compared" in codes(e)


@pytest.mark.parametrize(
    ("stage", "expected"),
    [
        (S.STUDENT, "eligible"),
        (S.FRESH_GRADUATE, "eligible"),
        (S.CAREER_SHIFTER, "ineligible"),
        (S.EXPERIENCED, "ineligible"),
    ],
)
def test_internships_are_for_students_and_recent_graduates(stage, expected) -> None:
    j = job(employment_type=EmploymentType.INTERNSHIP, seniority=SeniorityLevel.INTERN)
    c = candidate(career_stage=stage, years_experience=5 if stage is S.EXPERIENCED else 0)
    assert check_eligibility(c, j, DEFAULT_CONFIG).status == expected


def test_experience_within_tolerance_is_stretch_beyond_is_ineligible() -> None:
    pro = candidate(career_stage=S.EXPERIENCED, years_experience=3)
    assert (
        check_eligibility(
            pro, job(min_years_experience=4, seniority=SeniorityLevel.MID), DEFAULT_CONFIG
        ).status
        == "stretch"
    )
    far = check_eligibility(
        pro, job(min_years_experience=6, seniority=SeniorityLevel.SENIOR), DEFAULT_CONFIG
    )
    assert far.status == "ineligible"
    assert "experience_gap" in codes(far)
    assert "6 years" in far.reasons[0].message


def test_fresh_graduate_cannot_reach_senior_roles() -> None:
    j = job(seniority=SeniorityLevel.SENIOR, min_years_experience=5)
    e = check_eligibility(candidate(), j, DEFAULT_CONFIG)
    assert e.status == "ineligible"
    assert {"seniority_out_of_reach", "experience_gap"} <= codes(e)


def test_mid_role_for_fresh_graduate_needs_the_years_or_is_a_stretch() -> None:
    j = job(seniority=SeniorityLevel.MID, min_years_experience=1.5)
    e = check_eligibility(candidate(), j, DEFAULT_CONFIG)  # 0 years + 1 project credit
    assert e.status == "ineligible"  # mid is above the fresh-graduate cap without 1.5 years
    j2 = job(seniority=SeniorityLevel.MID, min_years_experience=1.0)
    assert check_eligibility(candidate(), j2, DEFAULT_CONFIG).status == "stretch"


# --- aggregation -----------------------------------------------------------------------------


def test_contributions_sum_to_the_score_and_weights_to_one() -> None:
    ev = evaluate(candidate(desired_salary_min=1, salary_currency="PHP"), job())
    comps = ev.compatibility.components
    assert sum(c.contribution for c in comps) == pytest.approx(ev.compatibility.score)
    known = [c for c in comps if c.score is not None]
    assert sum(c.effective_weight for c in known) == pytest.approx(1.0)
    assert 0 <= ev.compatibility.score <= 100


def test_unknown_components_are_excluded_not_scored_as_zero() -> None:
    full_skills = {"python": 3, "sql": 3, "postgresql": 3, "docker": 3}
    complete = evaluate(candidate(skills=full_skills), job())
    sparse = evaluate(candidate(skills=full_skills, preferred_work_mode=None, location=None), job())

    unknown = [c for c in sparse.compatibility.components if c.score is None]
    assert {c.name for c in unknown} >= {"location", "work_mode"}
    assert all(c.contribution == 0 and c.effective_weight == 0 for c in unknown)
    # Perfect on everything known → both score 100; only completeness differs.
    assert complete.compatibility.score == pytest.approx(100.0)
    assert sparse.compatibility.score == pytest.approx(100.0)
    assert sparse.compatibility.data_completeness < complete.compatibility.data_completeness


def test_missing_info_scores_higher_than_if_it_counted_as_zero() -> None:
    ev = evaluate(candidate(skills={"python": 2}, location=None, preferred_work_mode=None), job())
    comps = ev.compatibility.components
    zero_filled = sum(c.weight * (c.score or 0) for c in comps) / sum(c.weight for c in comps)
    assert ev.compatibility.score > zero_filled * 100


def test_perfect_match_scores_100() -> None:
    c = candidate(
        skills={"python": 4, "sql": 4, "postgresql": 4, "docker": 3},
        desired_salary_min=30000,
        salary_currency="PHP",
    )
    j = job(salary_min=30000, salary_max=40000, salary_currency="PHP")
    ev = evaluate(c, j)
    assert ev.compatibility.score == pytest.approx(100.0)
    assert ev.match_level == "strong"
    assert ev.eligibility.status == "eligible"
    assert ev.skill_gaps == ()


def test_scores_are_deterministic() -> None:
    c, j = candidate(skills={"python": 2, "react": 4}), job()
    assert evaluate(c, j) == evaluate(c, j)


# --- potential & gaps ------------------------------------------------------------------------


def test_potential_closes_skill_gaps_and_is_never_below_compatibility() -> None:
    c = candidate(skills={"python": 1})
    ev = evaluate(c, job())
    assert ev.potential > ev.compatibility.score
    assert [(g.slug, g.kind) for g in ev.skill_gaps] == [
        ("postgresql", "missing"),
        ("sql", "missing"),
        ("python", "below_level"),
        ("docker", "missing"),
    ]
    assert ev.skill_gaps[-1].required is False
    perfect = evaluate(
        candidate(skills={"python": 3, "sql": 3, "postgresql": 3, "docker": 3}), job()
    )
    assert perfect.potential == pytest.approx(perfect.compatibility.score)


def test_explanations_strengths_and_suggestions() -> None:
    c = candidate(skills={"python": 1, "sql": 3}, location=None)
    ev = evaluate(c, job(min_years_experience=1))
    assert any("Learn PostgreSQL" in s for s in ev.suggestions)
    assert any("Deepen your Python" in s for s in ev.suggestions)
    assert any("portfolio projects" in s for s in ev.suggestions)  # junior: projects, not years
    assert any("Add your location" in s for s in ev.suggestions)
    assert len(ev.suggestions) <= 5
    assert "Matches your target role 'Backend Engineer'." in ev.strengths
    assert not any("No minimum" in s for s in ev.strengths)  # neutral facts aren't strengths


def test_summary_states_eligibility_and_level() -> None:
    assert evaluate(candidate(), job()).summary.startswith("Strong match:")
    stretch = evaluate(candidate(skills={"python": 3}), job()).summary
    assert "A stretch: Missing 2 of 3 required skills" in stretch
    blocked = evaluate(candidate(skills={"react": 3}), job()).summary
    assert "Not eligible:" in blocked


# --- context-awareness -----------------------------------------------------------------------


def test_same_profile_scores_differently_by_career_stage() -> None:
    j = job(min_education_level=E.MASTER)
    scores = {
        stage: evaluate(candidate(career_stage=stage, years_experience=1), j).compatibility.score
        for stage in S
    }
    assert len(set(round(s, 3) for s in scores.values())) > 1


def test_skilled_fresh_graduate_beats_unskilled_one_despite_zero_experience() -> None:
    j = job(min_years_experience=1)
    skilled = evaluate(candidate(skills={"python": 3, "sql": 3, "postgresql": 3}), j)
    unskilled = evaluate(candidate(skills={"python": 1}), j)
    assert skilled.compatibility.score > unskilled.compatibility.score
    experience = next(c for c in skilled.compatibility.components if c.name == "experience")
    assert experience.score == 1.0  # projects/skills offset the missing job history


def test_student_is_not_penalised_for_missing_degree_or_experience() -> None:
    student = candidate(career_stage=S.STUDENT, education_level=E.HIGH_SCHOOL, years_experience=0)
    j = job(
        seniority=SeniorityLevel.INTERN,
        employment_type=EmploymentType.INTERNSHIP,
        min_education_level=E.BACHELOR,
    )
    ev = evaluate(student, j)
    assert ev.eligibility.status == "eligible"
    assert ev.compatibility.score >= 80


# --- ranking ---------------------------------------------------------------------------------


def test_rank_orders_by_compatibility_and_hides_ineligible_by_default() -> None:
    good = job(id=uuid.UUID(int=1), title="A Good Fit")
    weaker = job(id=uuid.UUID(int=2), title="B Partial", required_skills={"python": 2, "react": 2})
    blocked = job(id=uuid.UUID(int=3), title="C Blocked", required_skills={"react": 2})
    ranked = rank(candidate(), [blocked, weaker, good])
    assert [j.title for j, _ in ranked] == ["A Good Fit", "B Partial"]
    with_all = rank(candidate(), [blocked, weaker, good], include_ineligible=True)
    assert [j.title for j, _ in with_all][-1] == "C Blocked"


def test_rank_ties_are_broken_deterministically() -> None:
    twins = [job(id=uuid.UUID(int=i), title="Same") for i in (3, 1, 2)]
    ranked = rank(candidate(), twins)
    assert [j.id.int for j, _ in ranked] == [1, 2, 3]


# --- wording ---------------------------------------------------------------------------------


FORBIDDEN = re.compile(r"\b(probabilit\w*|chance\w*|likel\w*|odds|guarantee\w*)\b", re.I)


@pytest.mark.parametrize("stage", list(S))
def test_no_text_implies_hiring_probability(stage) -> None:
    for c in (candidate(career_stage=stage), candidate(career_stage=stage, skills={"react": 1})):
        for j in (job(), job(min_years_experience=5, seniority=SeniorityLevel.SENIOR)):
            ev = evaluate(c, j)
            texts = [ev.summary, *ev.strengths, *ev.suggestions]
            texts += [r.message for r in ev.eligibility.reasons]
            texts += [x for comp in ev.compatibility.components for x in comp.reasons]
            for text in texts:
                assert not FORBIDDEN.search(text), text
    assert "not a prediction or probability of being hired" in DISCLAIMER


# --- configuration ---------------------------------------------------------------------------


def test_default_weights_sum_to_one_for_every_stage() -> None:
    for stage in S:
        assert sum(DEFAULT_WEIGHTS[stage].values()) == pytest.approx(1.0)


@pytest.mark.parametrize(
    "weights_patch",
    [
        {"skills": 0.9},  # no longer sums to 1
        {"magic": 0.0},  # unknown component
        {"skills": -0.1, "proficiency": 0.48},  # negative
    ],
)
def test_invalid_config_is_rejected(weights_patch) -> None:
    weights = {stage: dict(w) for stage, w in DEFAULT_WEIGHTS.items()}
    weights[S.STUDENT].update(weights_patch)
    with pytest.raises(ValueError):
        ScoringConfig(weights=weights)


def test_custom_config_changes_results() -> None:
    weights = {stage: dict(w) for stage, w in DEFAULT_WEIGHTS.items()}
    for stage in S:
        weights[stage] = dict.fromkeys(weights[stage], 0.0) | {"skills": 1.0}
    skills_only = ScoringConfig(weights=weights)
    ev = evaluate(candidate(skills={"python": 3}), job(nice_to_have_skills={}), skills_only)
    assert ev.compatibility.score == pytest.approx(100 / 3)
    assert [c.name for c in ev.compatibility.components] == ["skills"]


def test_config_is_immutable() -> None:
    with pytest.raises((AttributeError, TypeError)):
        DEFAULT_CONFIG.weights[S.STUDENT] = {}  # type: ignore[index]
    with pytest.raises(AttributeError):
        DEFAULT_CONFIG.nice_to_have_share = 0.5  # type: ignore[misc]


# --- purity ----------------------------------------------------------------------------------


ENGINE_DIR = Path(__file__).resolve().parents[2] / "app" / "modules" / "recommendations" / "engine"


def test_engine_has_no_database_orm_or_http_imports() -> None:
    forbidden = ("sqlalchemy", "fastapi", "starlette", "pydantic", "app.core", "app.db")
    for path in ENGINE_DIR.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if isinstance(node, ast.Import | ast.ImportFrom):
                names = (
                    [node.module or ""]
                    if isinstance(node, ast.ImportFrom)
                    else [a.name for a in node.names]
                )
                for name in names:
                    assert not name.startswith(forbidden), f"{path.name} imports {name}"
                    if name.startswith("app.modules."):
                        assert name.startswith("app.modules.recommendations.engine"), (
                            f"{path.name} imports {name}"
                        )


def test_evaluate_does_not_mutate_inputs() -> None:
    c, j = candidate(skills={"python": 1}), job()
    before = (replace(c), replace(j))
    evaluate(c, j)
    assert (c, j) == before
