"""Enable pgvector extension.

This is the first and root Alembic revision (down_revision = None). It must
remain the first migration so that later phases' Vector(1024) columns have the
pgvector extension available before they are created. Never add a revision with
down_revision = None after this one.

CLAUDE.md compatibility flag:
  "CREATE EXTENSION IF NOT EXISTS vector must run before first Alembic migration"

Revision ID: 0001_enable_pgvector
Revises: None
Create Date: 2026-06-29
"""

from alembic import op

# Revision identifiers, used by Alembic.
revision = "0001_enable_pgvector"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Enable the pgvector extension in PostgreSQL.

    Uses IF NOT EXISTS so the migration is idempotent — safe to run on a
    database where the extension was already created manually. The
    pgvector/pgvector:pg16 Docker image ships the extension binary; this
    DDL activates it in the target schema.
    """
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade() -> None:
    """Remove the pgvector extension.

    Warning: this will fail if any Vector columns exist in the database.
    Drop all Vector columns before running a downgrade past this revision.
    """
    op.execute("DROP EXTENSION IF EXISTS vector")
