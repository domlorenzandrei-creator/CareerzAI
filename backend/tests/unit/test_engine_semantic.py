"""The semantic component inside the pure engine (similarity values are injected)."""

import re
import uuid

import pytest

from app.modules.recommendations.engine import DEFAULT_CONFIG, evaluate, rank
from app.modules.recommendations.engine.components import ScoringContext, score_semantic
from app.shared.enums import CareerStage as S
from tests.factories import candidate, job

CTX = DEFAULT_CONFIG


def semantic(similarity: float | None):
    signals = {} if similarity is None else {"semantic_similarity": similarity}
    return score_semantic(candidate(), job(), ScoringContext(DEFAULT_CONFIG, signals))


@pytest.mark.parametrize(
    ("similarity", "expected"),
    [(-0.2, 0.0), (0.40, 0.0), (0.575, 0.5), (0.75, 1.0), (0.95, 1.0)],
)
def test_similarity_maps_linearly_between_calibration_points(similarity, expected) -> None:
    assert semantic(similarity).score == pytest.approx(expected)


@pytest.mark.parametrize(
    ("similarity", "phrase"),
    [(0.72, "closely related"), (0.55, "somewhat related"), (0.42, "not closely related")],
)
def test_semantic_reason_wording(similarity, phrase) -> None:
    reason = semantic(similarity).reasons[0]
    assert phrase in reason
    assert f"text similarity {similarity:.2f}" in reason


def test_missing_similarity_is_unknown() -> None:
    result = semantic(None)
    assert result.score is None
    assert "rule-based" in result.reasons[0]


def test_unavailable_semantic_weight_is_shared_out() -> None:
    ev = evaluate(candidate(), job())
    part = next(c for c in ev.compatibility.components if c.name == "semantic")
    assert (part.score, part.effective_weight, part.contribution) == (None, 0.0, 0.0)
    known = [c for c in ev.compatibility.components if c.score is not None]
    assert sum(c.effective_weight for c in known) == pytest.approx(1.0)


def test_semantic_is_clearly_labelled_in_the_breakdown() -> None:
    ev = evaluate(candidate(), job(), signals={"semantic_similarity": 0.7})
    part = next(c for c in ev.compatibility.components if c.name == "semantic")
    assert part.label == "Semantic similarity"
    assert part.contribution > 0
    assert sum(c.contribution for c in ev.compatibility.components) == pytest.approx(
        ev.compatibility.score
    )


def test_higher_similarity_raises_compatibility() -> None:
    c, j = candidate(skills={"python": 2}), job()
    low = evaluate(c, j, signals={"semantic_similarity": 0.42}).compatibility.score
    high = evaluate(c, j, signals={"semantic_similarity": 0.74}).compatibility.score
    assert high > low


@pytest.mark.parametrize("similarity", [0.0, 0.99])
def test_semantic_never_changes_eligibility(similarity) -> None:
    blocked = job(required_skills={"react": 2})  # candidate lists none of the required skills
    for stage in S:
        c = candidate(career_stage=stage)
        without = evaluate(c, blocked).eligibility
        with_signal = evaluate(c, blocked, signals={"semantic_similarity": similarity}).eligibility
        assert with_signal == without
        assert with_signal.status == "ineligible"


def test_potential_keeps_the_same_semantic_signal() -> None:
    ev = evaluate(candidate(skills={"python": 1}), job(), signals={"semantic_similarity": 0.6})
    assert ev.potential >= ev.compatibility.score


def test_shifters_weight_semantics_most() -> None:
    weights = {stage: DEFAULT_CONFIG.weights[stage]["semantic"] for stage in S}
    assert max(weights, key=weights.get) is S.CAREER_SHIFTER


def test_deterministic_with_signals() -> None:
    jobs = [job(id=uuid.UUID(int=i), title=f"Job {i}") for i in (3, 1, 2)]
    signals = {uuid.UUID(int=i): {"semantic_similarity": 0.6} for i in (1, 2, 3)}
    first = rank(candidate(), jobs, signals_by_job=signals)
    second = rank(candidate(), list(reversed(jobs)), signals_by_job=signals)
    assert [j.id for j, _ in first] == [j.id for j, _ in second]
    assert [e for _, e in first] == [e for _, e in second]


def test_semantic_text_never_mentions_hiring_odds() -> None:
    banned = re.compile(r"\b(probabilit\w*|chance\w*|likel\w*|odds|guarantee\w*)\b", re.I)
    for sim in (0.1, 0.5, 0.9):
        ev = evaluate(candidate(), job(), signals={"semantic_similarity": sim})
        texts = [ev.summary, *ev.strengths, *ev.suggestions]
        texts += [r for c in ev.compatibility.components for r in c.reasons]
        assert not any(banned.search(t) for t in texts)
