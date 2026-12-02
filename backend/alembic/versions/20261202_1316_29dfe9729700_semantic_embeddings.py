"""semantic embeddings

Revision ID: 29dfe9729700
Revises: 2346e151eb72
Create Date: 2026-12-02 13:16:48.749577

Cached 384-d sentence embeddings (pgvector) for jobs and candidate profiles, one row per
(owner, model), plus an HNSW cosine index on job vectors. Hand-edited after autogenerate to
import pgvector's SQLAlchemy type.
"""

from collections.abc import Sequence

import pgvector.sqlalchemy
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "29dfe9729700"
down_revision: str | Sequence[str] | None = "2346e151eb72"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DIMENSION = 384  # all-MiniLM-L6-v2; must match app.shared.embeddings.EMBEDDING_DIMENSION


def _common_columns() -> list[sa.Column]:
    return [
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("embedding", pgvector.sqlalchemy.Vector(dim=DIMENSION), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")  # already enabled by f53ee22ad574

    op.create_table(
        "job_embeddings",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        *_common_columns(),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name=op.f("fk_job_embeddings_job_id_jobs"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job_embeddings")),
        sa.UniqueConstraint("job_id", "model", name=op.f("uq_job_embeddings_job_id_model")),
    )
    op.create_index(
        "ix_job_embeddings_embedding_hnsw",
        "job_embeddings",
        ["embedding"],
        unique=False,
        postgresql_using="hnsw",
        postgresql_with={"m": 16, "ef_construction": 64},
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.create_table(
        "profile_embeddings",
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        *_common_columns(),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["candidate_profiles.id"],
            name=op.f("fk_profile_embeddings_profile_id_candidate_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_profile_embeddings")),
        sa.UniqueConstraint(
            "profile_id", "model", name=op.f("uq_profile_embeddings_profile_id_model")
        ),
    )


def downgrade() -> None:
    op.drop_table("profile_embeddings")
    op.drop_index("ix_job_embeddings_embedding_hnsw", table_name="job_embeddings")
    op.drop_table("job_embeddings")
