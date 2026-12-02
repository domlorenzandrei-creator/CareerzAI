"""profile target roles and current title

Revision ID: 5dd0bd9bb266
Revises: eb997a2fc9d1
Create Date: 2026-12-02 12:23:05.661858

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5dd0bd9bb266"
down_revision: str | Sequence[str] | None = "eb997a2fc9d1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "candidate_profiles", sa.Column("current_title", sa.String(length=200), nullable=True)
    )
    # server_default '{}' lets existing rows get an empty list (safe on a non-empty table).
    op.add_column(
        "candidate_profiles",
        sa.Column(
            "target_roles",
            sa.ARRAY(sa.String(length=100)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    # Added by hand: autogenerate does not detect new CHECK constraints on existing tables.
    op.create_check_constraint(
        op.f("ck_candidate_profiles_target_roles_max"),
        "candidate_profiles",
        "cardinality(target_roles) <= 10",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_candidate_profiles_target_roles_max"), "candidate_profiles", type_="check"
    )
    op.drop_column("candidate_profiles", "target_roles")
    op.drop_column("candidate_profiles", "current_title")
