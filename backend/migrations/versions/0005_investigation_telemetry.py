"""add investigation_telemetry (ADR-010 operational explainability)

Revision ID: 0005
Revises: 0004
Create Date: 2026-06-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "investigation_telemetry",
        sa.Column(
            "investigation_id",
            sa.String(32),
            sa.ForeignKey("investigations.id"),
            primary_key=True,
        ),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("engine_version", sa.String(64), nullable=False),
        sa.Column("llm_calls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("embedding_calls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retrieval_calls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("chunks_retrieved", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cache_hits", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cache_misses", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("cost_currency", sa.String(8), nullable=False, server_default="USD"),
        sa.Column(
            "pricing_table_version", sa.String(32), nullable=False, server_default=""
        ),
        sa.Column("execution_fingerprint", sa.JSON(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("investigation_telemetry")
