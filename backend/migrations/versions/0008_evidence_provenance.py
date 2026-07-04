"""add PDF-backed provenance to evidence (ADR-017: document_id/page/chunk_id/hypothesis_id)

Revision ID: 0008
Revises: 0007
Create Date: 2026-07-01

The reasoning engine already produces these fields on EvidenceRef; they were
being dropped on persist (mapping did not carry them). Nullable / defaulted so
existing rows stay valid — they simply have no provenance until re-run.
"""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "evidence",
        sa.Column("document_id", sa.String(64), nullable=False, server_default=""),
    )
    op.add_column("evidence", sa.Column("page", sa.Integer(), nullable=True))
    op.add_column(
        "evidence",
        sa.Column("chunk_id", sa.String(128), nullable=False, server_default=""),
    )
    op.add_column("evidence", sa.Column("hypothesis_id", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("evidence", "hypothesis_id")
    op.drop_column("evidence", "chunk_id")
    op.drop_column("evidence", "page")
    op.drop_column("evidence", "document_id")
