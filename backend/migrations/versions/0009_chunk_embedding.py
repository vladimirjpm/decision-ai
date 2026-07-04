"""add embedding vector to chunks (ADR-017: semantic retrieval)

Revision ID: 0009
Revises: 0008
Create Date: 2026-07-02

Precomputed per-chunk embedding for the EmbeddingRetriever. JSON array of
floats, nullable — chunks ingested before this (or without an embedder) keep
NULL and are backfilled by scripts/backfill_embeddings.py. Read whole per
chunk, never queried by element, so a JSON column is the right shape at this
corpus size (brute-force cosine in Python, not pgvector).
"""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chunks", sa.Column("embedding", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("chunks", "embedding")
