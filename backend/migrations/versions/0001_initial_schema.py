"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-06-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "evidence_sources",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=False),
    )

    op.create_table(
        "investigations",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "parent_id",
            sa.String(32),
            sa.ForeignKey("investigations.id"),
            nullable=True,
            index=True,
        ),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("assumptions", sa.JSON(), nullable=False),
        sa.Column("constraints", sa.JSON(), nullable=False),
        sa.Column("challenge_description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "hypotheses",
        sa.Column("pk", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "investigation_id",
            sa.String(32),
            sa.ForeignKey("investigations.id"),
            nullable=False,
            index=True,
        ),
        sa.Column("hyp_id", sa.String(64), nullable=False),
        sa.Column("statement", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
    )

    op.create_table(
        "evidence",
        sa.Column("pk", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "investigation_id",
            sa.String(32),
            sa.ForeignKey("investigations.id"),
            nullable=False,
            index=True,
        ),
        sa.Column("source_id", sa.String(64), nullable=False),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=False),
        sa.Column("verdict", sa.String(16), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("relevance", sa.Float(), nullable=False),
        sa.UniqueConstraint(
            "investigation_id", "source_id", name="uq_evidence_inv_source"
        ),
    )

    op.create_table(
        "conclusions",
        sa.Column(
            "investigation_id",
            sa.String(32),
            sa.ForeignKey("investigations.id"),
            primary_key=True,
        ),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
    )

    op.create_table(
        "conclusion_support",
        sa.Column(
            "conclusion_id",
            sa.String(32),
            sa.ForeignKey("conclusions.investigation_id"),
            primary_key=True,
        ),
        sa.Column("evidence_source_id", sa.String(64), primary_key=True),
    )


def downgrade() -> None:
    op.drop_table("conclusion_support")
    op.drop_table("conclusions")
    op.drop_table("evidence")
    op.drop_table("hypotheses")
    op.drop_table("investigations")
    op.drop_table("evidence_sources")
