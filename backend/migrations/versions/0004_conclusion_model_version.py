"""add conclusions.confidence_model_version

Revision ID: 0004
Revises: 0003
Create Date: 2026-06-27
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "conclusions",
        sa.Column(
            "confidence_model_version",
            sa.String(length=32),
            nullable=False,
            server_default="",
        ),
    )


def downgrade() -> None:
    op.drop_column("conclusions", "confidence_model_version")
