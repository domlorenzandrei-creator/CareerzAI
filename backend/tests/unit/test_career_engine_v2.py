"""career-v2 (M10): skill alternatives and the semantic similarity component."""

import pytest
from pydantic import ValidationError

from app.modules.career_paths import engine
from app.modules.career_paths.catalog import DATA_FILE, CareerCatalog
from app.modules.career_paths.engine import rank
from app.shared.enums import CareerStage as S
from tests.factories import candidate
from tests.unit.test_career_engine import BY_SLUG, FORBIDDEN, NAMES, ROLES, comp, ev_for

# --- skill alternatives ----------------------------------------------------------------------


def test_any_backend_language_satisfies_backend_developer() -> None:
    java = candidate(skills={"java": 3, "sql": 3, "rest-api": 3, "git": 2, "mysql": 2})
    ev = ev_for(java, "backend-developer")
    assert ev.core_met == ev.core_total == 5
    assert comp(ev, "core_skills").score == 1.0
    assert "java" in ev.matched_skills and "mysql" in ev.matched_skills
    # The plan is personalised: the Java developer's first step shows Java, already done.
    assert ev.learning_plan[0].skills == ("java", "git")
    assert ev.learning_plan[0].completed


def test_alternatives_count_the_best_one_held() -> None:
    ev = ev_for(candidate(skills={"python": 1, "go": 3}), "backend-developer")
    assert "go" in ev.matched_skills
    assert all(g.slug not in {"python", "go"} for g in ev.skill_gaps)


def test_missing_group_lists_its_alternatives() -> None:
    ev = ev_for(candidate(skills={"sql": 3}), "cloud-engineer")
    gap = next(g for g in ev.skill_gaps if g.slug == "aws")
    assert gap.alternatives == ("azure", "gcp")
    assert any("AWS (or Microsoft Azure, Google Cloud)" in s for s in ev.next_steps), ev.next_steps
    azure = ev_for(candidate(skills={"azure": 2}), "cloud-engineer")
    assert all(g.slug not in {"aws", "azure", "gcp"} for g in azure.skill_gaps)


def test_below_level_alternative_is_the_reported_gap() -> None:
    ev = ev_for(candidate(skills={"vue": 1}), "frontend-developer")
    gap = next(g for g in ev.skill_gaps if g.core and g.slug == "vue")
    assert (gap.kind, gap.your_level, gap.expected_level, gap.alternatives) == (
        "below_level",
        1,
        2,
        (),
    )
    assert ev.potential_score > ev.fit_score


def test_alternatives_must_not_repeat_other_skills() -> None:
    import json

    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    role = data["roles"][0]
    role["core_skills"][0]["alternatives"] = [role["recommended_skills"][0]]
    with pytest.raises(ValidationError):
        CareerCatalog.model_validate(data)


# --- semantic similarity ---------------------------------------------------------------------


def test_semantic_similarity_is_one_small_component() -> None:
    c = candidate()
    rules_only = ev_for(c, "backend-developer")
    sims = dict.fromkeys(BY_SLUG, 0.4) | {"backend-developer": 0.75}
    ranked = {r.slug: ev for r, ev in rank(c, ROLES, NAMES, sims)}
    with_semantic = ranked["backend-developer"]
    assert comp(rules_only, "semantic").status == "unknown"
    assert comp(with_semantic, "semantic").score == 1.0
    assert with_semantic.fit_score > rules_only.fit_score
    assert with_semantic.fit_score - rules_only.fit_score <= 100 * engine.SEMANTIC_WEIGHT
    # Readiness, gaps and the plan don't depend on wording.
    assert with_semantic.readiness == rules_only.readiness
    assert with_semantic.skill_gaps == rules_only.skill_gaps
    assert "closely related in meaning (text similarity 0.75)" in " ".join(with_semantic.strengths)
    assert comp(ranked["data-analyst"], "semantic").score == 0.0


@pytest.mark.parametrize("stage", list(S))
def test_rules_only_scores_match_the_original_rule_weights(stage) -> None:
    """With the model unavailable, career-v2 scores equal the career-v1 rule weighting."""
    c = candidate(career_stage=stage, current_title="Support Agent")
    ev = ev_for(c, "it-support-specialist")
    column = list(S).index(stage)
    rule = {name: row[column] for name, row in engine._RULE_WEIGHTS.items()}
    known = {x.name: x.score for x in ev.components if x.score is not None}
    expected = 100 * sum(rule[n] * s for n, s in known.items()) / sum(rule[n] for n in known)
    assert ev.fit_score == pytest.approx(expected)


def test_completeness_ignores_semantic_when_it_is_unavailable() -> None:
    c = candidate(current_title="Backend Developer", years_experience=1, career_stage=S.EXPERIENCED)
    assert ev_for(c, "backend-developer").data_completeness == pytest.approx(1.0)
    ready_but_missing = {r.slug: e for r, e in rank(c, ROLES, NAMES, {})}["backend-developer"]
    assert ready_but_missing.data_completeness < 1.0


def test_semantic_wording_never_implies_hiring_odds() -> None:
    sims = {slug: 0.2 + i * 0.05 for i, slug in enumerate(BY_SLUG)}
    for _, ev in rank(candidate(), ROLES, NAMES, sims):
        for text in [*comp(ev, "semantic").reasons, *ev.strengths]:
            assert not FORBIDDEN.search(text), text
