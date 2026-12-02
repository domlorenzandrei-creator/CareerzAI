"""Declarative base class and mixins shared by all ORM models.

- The naming convention gives every index/constraint a predictable name. Without it,
  PostgreSQL invents names, and Alembic can't reliably drop or alter them in later migrations.
- `type_annotation_map` makes every `Mapped[datetime]` a timezone-aware `timestamptz` column.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, MetaData, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {datetime: DateTime(timezone=True)}


class UUIDPrimaryKeyMixin:
    """UUID primary key.

    Generated in Python (so the id is known before INSERT) and also defaulted in PostgreSQL
    (`gen_random_uuid()`) for rows inserted with raw SQL.
    """

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )


class TimestampMixin:
    """`created_at` / `updated_at`, set by the database. `updated_at` refreshes on ORM updates."""

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
