"""add engine-proposed evidence role taxonomy (ADR-023 Phase 1)

Revision ID: 0011
Revises: 0010
Create Date: 2026-07-04

Descriptive-only fields, no scoring impact. Empty string/NULL = unknown
(pre-ADR-023 rows) — the UI shows "Role not recorded for this run" rather
than a guessed label; the confidence model (v2/v3/v4) never reads these.
"""
from alembic import op
import sqlalchemy as sa

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "evidence",
        sa.Column("role", sa.String(32), nullable=False, server_default=""),
    )
    op.add_column(
        "evidence",
        sa.Column("comparison_group", sa.String(128), nullable=False, server_default=""),
    )
    op.add_column(
        "evidence",
        sa.Column("comparison_direction", sa.String(16), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("evidence", "comparison_direction")
    op.drop_column("evidence", "comparison_group")
    op.drop_column("evidence", "role")
