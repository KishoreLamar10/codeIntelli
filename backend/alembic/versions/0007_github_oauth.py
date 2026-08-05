"""Add github_access_token_encrypted to users.

Revision ID: 0007_github_oauth
Revises: 0006_user_verification
Create Date: 2026-08-05
"""

import sqlalchemy as sa

from alembic import op

revision = "0007_github_oauth"
down_revision = "0006_user_verification"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("github_access_token_encrypted", sa.String(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("users", "github_access_token_encrypted")
