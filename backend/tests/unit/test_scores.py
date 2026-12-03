"""Displayed scores: the number in a summary must equal the one the frontend shows in its ring.

The frontend rounds the published one-decimal score with Math.round. The same boundary table is in
frontend/src/__tests__/lib.test.ts: change both together.
"""

import pytest

from app.modules.career_paths import engine as career_engine
from app.modules.recommendations.engine import DEFAULT_CONFIG
from app.modules.recommendations.engine.eligibility import check_eligibility
from app.modules.recommendations.engine.explain import summary as job_summary
from app.shared.scores import published_score, whole_score
from tests.factories import candidate, job
from tests.unit.test_career_engine import BY_SLUG

# exact score → (published by the API, shown as a whole number)
CASES = [
    (0.0, 0.0, 0),
    (0.4, 0.4, 0),
    (0.5, 0.5, 1),
    (46.4, 46.4, 46),
    (46.44, 46.4, 46),  # just below: published as 46.4
    (46.46, 46.5, 47),  # published as 46.5, so the ring shows 47 (was "46/100" in the text)
    (46.5, 46.5, 47),  # exact half above an even number (Python alone rounds it to 46)
    (46.51, 46.5, 47),
    (46.6, 46.6, 47),
    (47.5, 47.5, 48),  # exact half above an odd number
    (74.5, 74.5, 75),  # next to a fit-level threshold
    (99.4, 99.4, 99),
    (99.5, 99.5, 100),
    (100.0, 100.0, 100),
]


@pytest.mark.parametrize(("score", "published", "whole"), CASES)
def test_score_rounding(score: float, published: float, whole: int) -> None:
    assert published_score(score) == published
    assert whole_score(score) == whole


def test_rounding_the_published_score_again_changes_nothing() -> None:
    for tenths in range(1001):
        published = tenths / 10
        assert whole_score(published) == (tenths + 5) // 10, published


@pytest.mark.parametrize(("score", "_published", "whole"), CASES)
def test_summaries_show_the_same_number_as_the_ring(
    score: float, _published: float, whole: int
) -> None:
    eligibility = check_eligibility(candidate(), job(), DEFAULT_CONFIG)
    assert f" {whole}/100 " in job_summary("partial", score, eligibility)

    role = BY_SLUG["machine-learning-engineer"]
    text = career_engine._summary(role, score, "moderate", "ready_now", (), None, 1.0)
    assert f"({whole}/100)" in text
