"""add engine-proposed source-authority label to evidence (ADR-022, confidence v4)

Revision ID: 0010
Revises: 0009
Create Date: 2026-07-04

Empty string = unknown (pre-v4 rows, scripted engine) — confidence v4 weighs
it neutrally, so existing rows stay valid and old scores stay reproducible.
"""
from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "evidence",
        sa.Column("source_authority", sa.String(32), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("evidence", "source_authority")
