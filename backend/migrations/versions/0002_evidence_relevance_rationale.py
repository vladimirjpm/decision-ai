"""add evidence.relevance_rationale

Revision ID: 0002
Revises: 0001
Create Date: 2026-06-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "evidence",
        sa.Column(
            "relevance_rationale",
            sa.Text(),
            nullable=False,
            server_default="",
        ),
    )


def downgrade() -> None:
    op.drop_column("evidence", "relevance_rationale")
