"""job catalogue: category, source, search, admin flag

Revision ID: 2346e151eb72
Revises: 5dd0bd9bb266
Create Date: 2026-12-02 12:44:09.713510

Hand-edited after autogenerate:
- `category` is added with a temporary server default so it also works on a non-empty table.
- CHECK constraints for `source`, `external_url` and `users.is_admin` are added explicitly
  (autogenerate doesn't emit CHECKs for altered columns or existing tables).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "2346e151eb72"
down_revision: str | Sequence[str] | None = "5dd0bd9bb266"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CATEGORIES = (
    "backend",
    "frontend",
    "fullstack",
    "data",
    "ai_ml",
    "cybersecurity",
    "cloud_devops",
    "it_support",
    "other",
)
SEARCH_VECTOR_SQL = (
    "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
    "setweight(to_tsvector('english', coalesce(company_name, '')), 'B') || "
    "setweight(to_tsvector('english', coalesce(description, '')), 'C')"
)


def upgrade() -> None:
    # --- users.is_admin ---
    op.add_column(
        "users",
        sa.Column("is_admin", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_users_guest_not_admin"), "users", "NOT (is_guest AND is_admin)"
    )

    # --- jobs.category (existing rows become 'other'; default removed afterwards) ---
    op.add_column(
        "jobs",
        sa.Column("category", sa.String(length=13), server_default="other", nullable=False),
    )
    op.alter_column("jobs", "category", server_default=None)
    op.create_check_constraint(
        op.f("ck_jobs_category"),
        "jobs",
        "category IN (" + ", ".join(f"'{c}'" for c in CATEGORIES) + ")",
    )

    # --- jobs.source: free text → 'sample' | 'external' ---
    op.alter_column(
        "jobs",
        "source",
        existing_type=sa.VARCHAR(length=50),
        type_=sa.String(length=8),
        existing_nullable=False,
        existing_server_default=sa.text("'sample'::character varying"),
    )
    op.create_check_constraint(op.f("ck_jobs_source"), "jobs", "source IN ('sample', 'external')")

    # --- provenance ---
    op.add_column("jobs", sa.Column("source_key", sa.String(length=120), nullable=True))
    op.create_unique_constraint(op.f("uq_jobs_source_key"), "jobs", ["source_key"])
    op.add_column("jobs", sa.Column("external_url", sa.String(length=500), nullable=True))
    op.create_check_constraint(
        op.f("ck_jobs_external_url_iff_external"),
        "jobs",
        "(source = 'external') = (external_url IS NOT NULL)",
    )
    op.create_check_constraint(
        op.f("ck_jobs_external_url_https"), "jobs", "external_url ~ '^https://'"
    )

    # --- full-text search (generated column + GIN index) ---
    op.add_column(
        "jobs",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(SEARCH_VECTOR_SQL, persisted=True),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_jobs_search_vector", "jobs", ["search_vector"], unique=False, postgresql_using="gin"
    )

    # --- listing indexes ---
    op.create_index("ix_jobs_active_category", "jobs", ["is_active", "category"], unique=False)
    op.create_index("ix_jobs_active_created_at", "jobs", ["is_active", "created_at"], unique=False)
    op.create_index("ix_jobs_active_work_mode", "jobs", ["is_active", "work_mode"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_jobs_active_work_mode", table_name="jobs")
    op.drop_index("ix_jobs_active_created_at", table_name="jobs")
    op.drop_index("ix_jobs_active_category", table_name="jobs")
    op.drop_index("ix_jobs_search_vector", table_name="jobs", postgresql_using="gin")
    op.drop_column("jobs", "search_vector")
    op.drop_constraint(op.f("ck_jobs_external_url_https"), "jobs", type_="check")
    op.drop_constraint(op.f("ck_jobs_external_url_iff_external"), "jobs", type_="check")
    op.drop_column("jobs", "external_url")
    op.drop_constraint(op.f("uq_jobs_source_key"), "jobs", type_="unique")
    op.drop_column("jobs", "source_key")
    op.drop_constraint(op.f("ck_jobs_source"), "jobs", type_="check")
    op.alter_column(
        "jobs",
        "source",
        existing_type=sa.String(length=8),
        type_=sa.VARCHAR(length=50),
        existing_nullable=False,
        existing_server_default=sa.text("'sample'::character varying"),
    )
    op.drop_constraint(op.f("ck_jobs_category"), "jobs", type_="check")
    op.drop_column("jobs", "category")
    op.drop_constraint(op.f("ck_users_guest_not_admin"), "users", type_="check")
    op.drop_column("users", "is_admin")
