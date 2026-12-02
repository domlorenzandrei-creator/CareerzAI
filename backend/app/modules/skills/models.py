from __future__ import annotations

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Skill(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Canonical skill in the shared taxonomy (reference data, e.g. "PostgreSQL")."""

    __tablename__ = "skills"
    __table_args__ = (
        CheckConstraint("slug = lower(slug)", name="slug_lowercase"),
        CheckConstraint("length(trim(name)) > 0", name="name_not_blank"),
    )

    name: Mapped[str] = mapped_column(String(100), unique=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    category: Mapped[str | None] = mapped_column(String(50), index=True)

    aliases: Mapped[list[SkillAlias]] = relationship(
        back_populates="skill", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self) -> str:
        return f"<Skill {self.slug}>"


class SkillAlias(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Alternative spelling mapped to a canonical skill (e.g. "postgres" → PostgreSQL)."""

    __tablename__ = "skill_aliases"
    __table_args__ = (CheckConstraint("alias = lower(alias)", name="alias_lowercase"),)

    skill_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("skills.id", ondelete="CASCADE"), index=True
    )
    alias: Mapped[str] = mapped_column(String(100), unique=True)

    skill: Mapped[Skill] = relationship(back_populates="aliases")
