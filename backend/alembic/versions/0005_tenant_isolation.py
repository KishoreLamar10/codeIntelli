"""Add owner_id to ingestion_jobs and code_embeddings for tenant isolation.

code_embeddings.fqn moves from a global unique constraint to a composite
(fqn, owner_id) unique constraint — two users ingesting the same public repo
now each get their own row, so one re-ingesting never overwrites (and
silently un-shares) another user's search access.

Revision ID: 0005_tenant_isolation
Revises: 0004_users
Create Date: 2026-08-04
"""

import sqlalchemy as sa

from alembic import op

revision = "0005_tenant_isolation"
down_revision = "0004_users"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ingestion_jobs",
        sa.Column("owner_id", sa.String(), nullable=False, server_default="unknown"),
    )
    op.alter_column("ingestion_jobs", "owner_id", server_default=None)
    op.create_index("ix_ingestion_jobs_owner_id", "ingestion_jobs", ["owner_id"])

    op.add_column(
        "code_embeddings",
        sa.Column("owner_id", sa.String(), nullable=False, server_default="unknown"),
    )
    op.alter_column("code_embeddings", "owner_id", server_default=None)
    op.create_index("ix_code_embeddings_owner_id", "code_embeddings", ["owner_id"])

    op.drop_constraint("code_embeddings_fqn_key", "code_embeddings", type_="unique")
    op.create_unique_constraint(
        "uq_code_embeddings_fqn_owner", "code_embeddings", ["fqn", "owner_id"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_code_embeddings_fqn_owner", "code_embeddings", type_="unique")
    op.create_unique_constraint("code_embeddings_fqn_key", "code_embeddings", ["fqn"])
    op.drop_index("ix_code_embeddings_owner_id", table_name="code_embeddings")
    op.drop_column("code_embeddings", "owner_id")
    op.drop_index("ix_ingestion_jobs_owner_id", table_name="ingestion_jobs")
    op.drop_column("ingestion_jobs", "owner_id")
