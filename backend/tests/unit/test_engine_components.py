"""Each scoring component in isolation (pure functions, no database)."""

import pytest

from app.modules.recommendations.engine.components import (
    COMPONENTS,
    ScoringContext,
    effective_years,
    score_education,
    score_experience,
    score_location,
    score_proficiency,
    score_role_relevance,
    score_salary,
    score_seniority,
    score_skills,
    score_work_mode,
)
from app.modules.recommendations.engine.config import COMPONENT_LABELS, DEFAULT_CONFIG
from app.modules.recommendations.engine.text import role_tokens
from app.shared.enums import CareerStage as S
from app.shared.enums import EducationLevel as E
from app.shared.enums import JobCategory, SeniorityLevel
from app.shared.enums import WorkMode as W
from tests.factories import candidate, job

CTX = ScoringContext(DEFAULT_CONFIG)


def test_every_configured_component_is_registered() -> None:
    assert set(COMPONENTS) == set(COMPONENT_LABELS)


# --- skills ----------------------------------------------------------------------------------


def test_skills_full_coverage_with_nice_to_have() -> None:
    c = candidate(skills={"python": 3, "sql": 3, "postgresql": 3, "docker": 2})
    assert score_skills(c, job(), CTX).score == pytest.approx(1.0)


def test_required_skills_outweigh_nice_to_have() -> None:
    only_nice = score_skills(candidate(skills={"docker": 5}), job(), CTX).score
    one_required = score_skills(candidate(skills={"python": 3}), job(), CTX).score
    assert only_nice == pytest.approx(0.2)  # nice share only
    assert one_required == pytest.approx(0.8 * 1 / 3)
    two_required = score_skills(candidate(skills={"python": 3, "sql": 3}), job(), CTX).score
    assert two_required > only_nice


def test_skills_without_nice_to_have_use_required_coverage_only() -> None:
    r = score_skills(candidate(skills={"python": 3}), job(nice_to_have_skills={}), CTX)
    assert r.score == pytest.approx(1 / 3)
    assert "Missing required: PostgreSQL, SQL." in r.reasons


def test_skills_unknown_when_candidate_lists_none() -> None:
    assert score_skills(candidate(skills={}), job(), CTX).score is None


# --- proficiency -----------------------------------------------------------------------------


def test_proficiency_partial_credit_below_expected_level() -> None:
    c = candidate(skills={"python": 1, "sql": 2, "postgresql": 4})
    r = score_proficiency(c, job(), CTX)  # expected 2 each: 0.5, 1, 1
    assert r.score == pytest.approx((0.5 + 1 + 1) / 3)
    assert any("Python: you're at level 1, the role expects 2." in x for x in r.reasons)


def test_proficiency_uses_seniority_default_when_job_states_none() -> None:
    j = job(seniority=SeniorityLevel.SENIOR, required_skills={"python": None})
    assert score_proficiency(candidate(skills={"python": 2}), j, CTX).score == pytest.approx(0.5)


def test_proficiency_unknown_without_matching_required_skills() -> None:
    assert score_proficiency(candidate(skills={"react": 5}), job(), CTX).score is None


# --- experience ------------------------------------------------------------------------------


def test_no_experience_requirement_is_neutral_full_score() -> None:
    r = score_experience(candidate(), job(), CTX)
    assert (r.score, r.neutral) == (1.0, True)


def test_junior_project_credit_offsets_missing_job_history() -> None:
    """A fresh graduate with every required skill gets a year of project credit."""
    j = job(min_years_experience=1)
    skilled = candidate(skills={"python": 3, "sql": 3, "postgresql": 3})
    unskilled = candidate(skills={"react": 3})
    assert effective_years(skilled, j, DEFAULT_CONFIG) == pytest.approx(1.0)
    assert score_experience(skilled, j, CTX).score == 1.0
    assert score_experience(unskilled, j, CTX).score < 1.0


def test_career_shifter_previous_years_count_partially() -> None:
    shifter = candidate(career_stage=S.CAREER_SHIFTER, years_experience=10, skills={})
    assert effective_years(shifter, job(), DEFAULT_CONFIG) == pytest.approx(3.0)


def test_experienced_years_count_fully_without_project_credit() -> None:
    pro = candidate(career_stage=S.EXPERIENCED, years_experience=4)
    assert effective_years(pro, job(), DEFAULT_CONFIG) == pytest.approx(4.0)


def test_experience_shortfall_decays_linearly() -> None:
    pro = candidate(career_stage=S.EXPERIENCED, years_experience=2)
    assert score_experience(pro, job(min_years_experience=3), CTX).score == pytest.approx(2 / 3)
    assert score_experience(pro, job(min_years_experience=8), CTX).score == 0.0


# --- seniority -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("stage", "years", "level", "expected"),
    [
        (S.STUDENT, 0, SeniorityLevel.INTERN, 1.0),
        (S.STUDENT, 0, SeniorityLevel.ENTRY, 1.0),
        (S.FRESH_GRADUATE, 0, SeniorityLevel.ENTRY, 1.0),
        (S.FRESH_GRADUATE, 0, SeniorityLevel.MID, 0.7),
        (S.FRESH_GRADUATE, 0, SeniorityLevel.SENIOR, 0.3),
        (S.CAREER_SHIFTER, 12, SeniorityLevel.ENTRY, 1.0),  # new field: entry, despite 12 years
        (S.EXPERIENCED, 6, SeniorityLevel.SENIOR, 1.0),
        (S.EXPERIENCED, 6, SeniorityLevel.MID, 0.8),
        (S.EXPERIENCED, 10, SeniorityLevel.ENTRY, 0.3),
    ],
)
def test_seniority_fit(stage, years, level, expected) -> None:
    c = candidate(career_stage=stage, years_experience=years)
    assert score_seniority(c, job(seniority=level), CTX).score == expected


# --- education -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("stage", "years", "have", "expected"),
    [
        (S.FRESH_GRADUATE, 0, E.MASTER, 1.0),
        (S.STUDENT, 0, E.HIGH_SCHOOL, 0.8),  # degree assumed in progress
        (S.EXPERIENCED, 6, E.ASSOCIATE, 0.7),  # experience as equivalent
        (S.FRESH_GRADUATE, 0, E.ASSOCIATE, 0.5),
        (S.FRESH_GRADUATE, 0, E.HIGH_SCHOOL, 0.25),
        (S.FRESH_GRADUATE, 0, None, None),  # unknown, not negative
    ],
)
def test_education(stage, years, have, expected) -> None:
    c = candidate(career_stage=stage, years_experience=years, education_level=have)
    assert score_education(c, job(min_education_level=E.BACHELOR), CTX).score == expected


def test_no_education_requirement_is_neutral() -> None:
    r = score_education(candidate(education_level=None), job(), CTX)
    assert (r.score, r.neutral) == (1.0, True)


# --- location & work mode --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mine", "theirs", "mode", "expected"),
    [
        ("Manila, Philippines", "Manila, Philippines", W.ONSITE, 1.0),
        ("manila", "Manila, Philippines", W.HYBRID, 1.0),
        ("Cebu City, Philippines", "Manila, Philippines", W.HYBRID, 0.6),
        ("Singapore", "Manila, Philippines", W.ONSITE, 0.2),
        ("Singapore", "Manila, Philippines", W.REMOTE, 1.0),  # remote: location irrelevant
        (None, "Manila, Philippines", W.ONSITE, None),
        ("Manila", None, W.ONSITE, None),
    ],
)
def test_location(mine, theirs, mode, expected) -> None:
    r = score_location(candidate(location=mine), job(location=theirs, work_mode=mode), CTX)
    assert r.score == expected


@pytest.mark.parametrize(
    ("preferred", "offered", "expected"),
    [
        (W.REMOTE, W.REMOTE, 1.0),
        (W.REMOTE, W.HYBRID, 0.6),
        (W.REMOTE, W.ONSITE, 0.2),
        (W.ONSITE, W.REMOTE, 0.6),
        (None, W.ONSITE, None),
    ],
)
def test_work_mode(preferred, offered, expected) -> None:
    r = score_work_mode(candidate(preferred_work_mode=preferred), job(work_mode=offered), CTX)
    assert r.score == expected


# --- role relevance --------------------------------------------------------------------------


def test_role_tokens_normalise_titles() -> None:
    assert role_tokens("Senior Back-End Developer (Python)") == {"backend", "engineer", "python"}
    assert role_tokens("Full Stack Dev") == {"fullstack", "engineer"}


@pytest.mark.parametrize(
    ("targets", "title", "category", "expected"),
    [
        (["Backend Engineer"], "Junior Backend Developer", JobCategory.BACKEND, 1.0),
        (["Python Developer"], "Backend Engineer (Python)", JobCategory.BACKEND, 1.0),
        (["Data Analyst"], "Data Engineer", JobCategory.DATA, 0.75),  # analyst via family
        (["Data Analyst"], "React Developer", JobCategory.FRONTEND, 0.0),
        (["UX Writer", "Frontend Developer"], "React Frontend Dev", JobCategory.FRONTEND, 1.0),
    ],
)
def test_role_relevance(targets, title, category, expected) -> None:
    r = score_role_relevance(
        candidate(target_roles=targets), job(title=title, category=category), CTX
    )
    assert r.score == pytest.approx(expected)


def test_role_relevance_unknown_without_targets() -> None:
    assert score_role_relevance(candidate(target_roles=()), job(), CTX).score is None


def test_shifter_previous_title_is_not_a_target_but_experienced_title_is() -> None:
    j = job(title="Math Teacher", category=JobCategory.OTHER)
    shifter = candidate(
        career_stage=S.CAREER_SHIFTER, current_title="Math Teacher", target_roles=()
    )
    pro = candidate(career_stage=S.EXPERIENCED, current_title="Math Teacher", target_roles=())
    assert score_role_relevance(shifter, j, CTX).score is None
    assert score_role_relevance(pro, j, CTX).score == 1.0


# --- salary ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("wanted", "cur", "job_salary", "expected"),
    [
        (50000, "PHP", (40000, 60000, "PHP"), 1.0),
        (50000, "PHP", (30000, 37500, "PHP"), 0.5),  # tops out at 75% → 0.5
        (50000, "PHP", (10000, 20000, "PHP"), 0.0),
        (50000, "PHP", (3000, 4000, "USD"), None),  # different currency: not comparable
        (50000, "PHP", (None, None, None), None),
        (None, None, (40000, 60000, "PHP"), None),
    ],
)
def test_salary(wanted, cur, job_salary, expected) -> None:
    lo, hi, currency = job_salary
    r = score_salary(
        candidate(desired_salary_min=wanted, salary_currency=cur),
        job(salary_min=lo, salary_max=hi, salary_currency=currency),
        CTX,
    )
    assert r.score == (expected if expected is None else pytest.approx(expected))
