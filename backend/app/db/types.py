"""Reusable column types."""

from enum import StrEnum

from sqlalchemy import Enum


def str_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    """Store a Python StrEnum as VARCHAR + CHECK constraint (not a native PostgreSQL ENUM).

    Why: native PG enums need special, non-transactional-friendly migrations whenever a value
    is added or renamed. VARCHAR + CHECK gives the same data safety with ordinary migrations.
    The stored strings are the enum *values* (e.g. "career_shifter").
    """
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        validate_strings=True,
        values_callable=lambda members: [m.value for m in members],
        length=max(len(m.value) for m in enum_cls),
    )
