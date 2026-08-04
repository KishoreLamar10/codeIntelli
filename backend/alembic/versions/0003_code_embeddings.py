"""Create code_embeddings table with HNSW cosine index.

Revision ID: 0003_code_embeddings
Revises: 0002_ingestion_jobs
Create Date: 2026-08-04
"""

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

from alembic import op

revision = "0003_code_embeddings"
down_revision = "0002_ingestion_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "code_embeddings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("fqn", sa.String(), nullable=False, unique=True),
        sa.Column("file_path", sa.String(), nullable=False),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(1024), nullable=False),
        sa.Column("job_id", sa.String(), sa.ForeignKey("ingestion_jobs.id"), nullable=False),
    )
    # HNSW index must be raw DDL — op.create_index does not support the
    # USING hnsw (...) WITH (...) syntax pgvector requires.
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_code_embeddings_hnsw "
        "ON code_embeddings USING hnsw (embedding vector_cosine_ops) "
        "WITH (m = 16, ef_construction = 64)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_code_embeddings_hnsw")
    op.drop_table("code_embeddings")
