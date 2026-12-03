"""How a 0-100 score is shown to people. Display only: scoring and ranking use the exact value.

The API publishes scores with one decimal, and the frontend rounds that published number to a whole
one (`wholeScore` in frontend/src/lib/format.ts). Text written by the backend must start from the
same published number and round the same way, or a score ring can say 47 next to "46/100".
"""

import math


def published_score(score: float) -> float:
    """The score as the API returns it (one decimal)."""
    return round(score, 1)


def whole_score(score: float) -> int:
    """The score as a whole number, half up like JavaScript's Math.round (46.5 → 47).

    Python's own rounding sends halves to the even number (46.5 → 46).
    """
    return math.floor(published_score(score) + 0.5)
