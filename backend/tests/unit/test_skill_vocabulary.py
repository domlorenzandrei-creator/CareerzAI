"""The shipped skill vocabulary file must be internally consistent (no database)."""

from collections import Counter

import pytest

from app.modules.skills.service import load_seed_file, normalize_skill_text

ENTRIES = load_seed_file()


def test_seed_file_has_a_useful_vocabulary() -> None:
    assert len(ENTRIES) >= 50
    assert len({e.category for e in ENTRIES}) >= 5


def test_slugs_and_names_are_unique() -> None:
    assert not [s for s, n in Counter(e.slug for e in ENTRIES).items() if n > 1]
    assert not [s for s, n in Counter(e.name.lower() for e in ENTRIES).items() if n > 1]


def test_aliases_never_point_at_two_different_skills() -> None:
    """Each normalised alias/slug/name must identify exactly one skill."""
    owner: dict[str, str] = {}
    for entry in ENTRIES:
        keys = {entry.slug, normalize_skill_text(entry.name)}
        keys |= {normalize_skill_text(a) for a in entry.aliases}
        for key in keys:
            assert owner.setdefault(key, entry.slug) == entry.slug, (
                f"{key!r} maps to both {owner[key]} and {entry.slug}"
            )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("  Node.JS ", "node.js"), ("Machine   Learning", "machine learning"), ("", "")],
)
def test_normalize_skill_text(raw: str, expected: str) -> None:
    assert normalize_skill_text(raw) == expected
