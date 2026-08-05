"""Add is_verified to users.

Revision ID: 0006_user_verification
Revises: 0005_tenant_isolation
Create Date: 2026-08-05
"""

import sqlalchemy as sa

from alembic import op

revision = "0006_user_verification"
down_revision = "0005_tenant_isolation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default="false"),
    )


def downgrade() -> None:
    op.drop_column("users", "is_verified")
