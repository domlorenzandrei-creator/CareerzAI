"""The curated career-role dataset: complete, internally consistent, and using real skill slugs."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.modules.career_paths.catalog import DATA_FILE, CareerCatalog, get_catalog, load_catalog
from app.shared.enums import JobCategory

SKILLS_FILE = Path(__file__).resolve().parents[2] / "data" / "skills.json"
REQUIRED_ROLES = {
    "Backend Developer",
    "Python Developer",
    "API Developer",
    "Frontend Developer",
    "Full-Stack Developer",
    "Data Analyst",
    "Data Engineer",
    "Data Scientist",
    "Machine Learning Engineer",
    "AI Application Developer",
    "Cybersecurity Analyst",
    "Cloud Engineer",
    "DevOps Engineer",
    "IT Support Specialist",
    "Systems Administrator",
}


@pytest.fixture(scope="module")
def raw() -> dict:
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def test_catalog_loads_and_contains_the_required_roles() -> None:
    catalog = load_catalog()
    assert {r.name for r in catalog.roles} >= REQUIRED_ROLES
    assert get_catalog() is get_catalog()  # cached


def test_every_skill_reference_exists_in_the_vocabulary() -> None:
    vocabulary = {s["slug"] for s in json.loads(SKILLS_FILE.read_text(encoding="utf-8"))}
    for role in load_catalog().roles:
        unknown = role.all_skill_slugs() - vocabulary
        assert not unknown, f"{role.slug}: unknown skills {sorted(unknown)}"


def test_every_role_is_useful_and_maps_to_a_job_category() -> None:
    for role in load_catalog().roles:
        assert role.category in JobCategory
        assert role.summary and role.responsibilities and role.learning_steps
        assert len(role.core_skills) >= 3 and role.recommended_skills and role.field_keywords
        assert role.related_roles, f"{role.slug} has no related roles"
        assert role.entry_pathways
        if not role.entry_friendly:
            assert role.stepping_stones, f"{role.slug} needs a route in"
        # Learning steps should cover the core skills, so the plan leads somewhere.
        covered = {s for step in role.learning_steps for s in step.skills}
        assert {c.skill for c in role.core_skills} <= covered, role.slug


def test_aliases_do_not_collide_across_roles() -> None:
    seen: dict[str, str] = {}
    for role in load_catalog().roles:
        for phrase in (role.name, *role.aliases):
            key = phrase.lower()
            assert seen.setdefault(key, role.slug) == role.slug, f"'{phrase}' used twice"


def _broken(raw: dict, mutate) -> str:
    data = json.loads(json.dumps(raw))
    mutate(data["roles"])
    return json.dumps(data)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda roles: roles.append(roles[0]),  # duplicate slug
        lambda roles: roles[0]["related_roles"].append("astronaut"),  # unknown reference
        lambda roles: roles[0]["related_roles"].append(roles[0]["slug"]),  # self-reference
        lambda roles: roles[0]["entry_skills"].append("figma"),  # entry skill not core
        lambda roles: roles[0]["recommended_skills"].append(roles[0]["core_skills"][0]["skill"]),
        lambda roles: roles[0]["core_skills"][0].update(level=9),
        lambda roles: roles[0].update(category="astronomy"),
        lambda roles: roles[0].update(salary="unknown field"),
    ],
)
def test_invalid_catalogues_are_rejected(raw: dict, mutate) -> None:
    with pytest.raises(ValidationError):
        CareerCatalog.model_validate_json(_broken(raw, mutate))
