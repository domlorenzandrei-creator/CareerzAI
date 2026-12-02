"""The curated career-role catalogue: `backend/data/career_roles.json`, validated on load.

Roles are read-only reference data versioned with the code (like the sample job templates), so
they're loaded from the file instead of a database table: no migration, no seeding step, and a
change is reviewed in a normal diff. Skill slugs are checked against the skill vocabulary by a
test (`test_career_catalog.py`).
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.career_paths.engine import LearningStep, RoleFacts, RoleSkill
from app.shared.enums import JobCategory

DATA_FILE = Path(__file__).resolve().parents[3] / "data" / "career_roles.json"

Slug = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9\-]*$", max_length=100)]
Text = Annotated[str, Field(min_length=1, max_length=500)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CoreSkillEntry(_Strict):
    skill: Slug
    level: int = Field(ge=1, le=5)
    # Skills that satisfy the same requirement (e.g. Java or Go instead of Python).
    alternatives: list[Slug] = Field(default_factory=list, max_length=10)


class LearningStepEntry(_Strict):
    title: Text
    skills: list[Slug] = Field(min_length=1)
    detail: Text


class CareerRoleEntry(_Strict):
    slug: Slug
    name: Annotated[str, Field(min_length=1, max_length=100)]
    category: JobCategory
    aliases: list[Text] = Field(default_factory=list)
    summary: Text
    responsibilities: list[Text] = Field(min_length=1)
    core_skills: list[CoreSkillEntry] = Field(min_length=2)
    recommended_skills: list[Slug] = Field(default_factory=list)
    entry_skills: list[Slug] = Field(min_length=1)
    transferable_skills: list[Slug] = Field(default_factory=list)
    field_keywords: list[Text] = Field(default_factory=list)
    entry_friendly: bool
    related_roles: list[Slug] = Field(default_factory=list)
    stepping_stones: list[Slug] = Field(default_factory=list)
    entry_pathways: list[Text] = Field(default_factory=list)
    learning_steps: list[LearningStepEntry] = Field(min_length=1)
    certifications: list[Text] = Field(default_factory=list)
    learning_topics: list[Text] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> "CareerRoleEntry":
        core = [c.skill for c in self.core_skills]
        options = [s for c in self.core_skills for s in (c.skill, *c.alternatives)]
        if len(options) != len(set(options)) or len(self.recommended_skills) != len(
            set(self.recommended_skills)
        ):
            raise ValueError(f"{self.slug}: duplicate skill")
        if set(options) & set(self.recommended_skills):
            raise ValueError(f"{self.slug}: a skill is both core and recommended")
        if not set(self.entry_skills) <= set(core):
            raise ValueError(f"{self.slug}: entry_skills must be core skills")
        if self.slug in self.related_roles or self.slug in self.stepping_stones:
            raise ValueError(f"{self.slug}: refers to itself")
        return self

    def all_skill_slugs(self) -> set[str]:
        slugs = {s for c in self.core_skills for s in (c.skill, *c.alternatives)}
        slugs |= {*self.recommended_skills, *self.transferable_skills}
        slugs |= {s for step in self.learning_steps for s in step.skills}
        return slugs

    def to_facts(self) -> RoleFacts:
        return RoleFacts(
            slug=self.slug,
            name=self.name,
            category=self.category.value,
            aliases=tuple(self.aliases),
            core_skills=tuple(
                RoleSkill(c.skill, c.level, tuple(c.alternatives)) for c in self.core_skills
            ),
            recommended_skills=tuple(self.recommended_skills),
            entry_skills=tuple(self.entry_skills),
            transferable_skills=tuple(self.transferable_skills),
            field_keywords=tuple(self.field_keywords),
            entry_friendly=self.entry_friendly,
            related_roles=tuple(self.related_roles),
            stepping_stones=tuple(self.stepping_stones),
            learning_steps=tuple(
                LearningStep(s.title, tuple(s.skills), s.detail) for s in self.learning_steps
            ),
        )


class CareerCatalog(_Strict):
    version: str
    notes: str = ""
    roles: list[CareerRoleEntry] = Field(min_length=1)

    @model_validator(mode="after")
    def _references(self) -> "CareerCatalog":
        slugs = [r.slug for r in self.roles]
        if len(slugs) != len(set(slugs)):
            raise ValueError("duplicate role slug")
        names = [r.name.lower() for r in self.roles]
        if len(names) != len(set(names)):
            raise ValueError("duplicate role name")
        for role in self.roles:
            unknown = (set(role.related_roles) | set(role.stepping_stones)) - set(slugs)
            if unknown:
                raise ValueError(f"{role.slug}: unknown related roles {sorted(unknown)}")
        return self

    def get(self, slug: str) -> CareerRoleEntry | None:
        return next((r for r in self.roles if r.slug == slug), None)


def load_catalog(path: Path = DATA_FILE) -> CareerCatalog:
    return CareerCatalog.model_validate_json(path.read_text(encoding="utf-8"))


@lru_cache
def get_catalog() -> CareerCatalog:
    """The validated catalogue, loaded once per process (a broken file fails loudly)."""
    return load_catalog()


@lru_cache
def get_role_facts() -> tuple[RoleFacts, ...]:
    return tuple(role.to_facts() for role in get_catalog().roles)
