"""enable pgvector extension

Revision ID: f53ee22ad574
Revises:
Create Date: 2026-12-02 11:46:22.101028

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f53ee22ad574"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # IF NOT EXISTS: the dev database already had pgvector enabled before migrations existed.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade() -> None:
    # Intentionally a no-op. The extension may have been enabled before this migration ran
    # (it was, on the dev DB), and dropping it would destroy any vector data. Removing it is a
    # manual, deliberate admin action: DROP EXTENSION vector;
    pass
