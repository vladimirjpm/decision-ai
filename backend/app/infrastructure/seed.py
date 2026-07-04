"""Seed the evidence_sources catalog into PostgreSQL (idempotent)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from .db.models import EvidenceSourceModel
from .reasoning.catalog import SOURCES


def seed_evidence_sources(session: Session) -> int:
    """Insert any catalog sources missing from the table. Returns count added."""
    added = 0
    for record in SOURCES.values():
        if session.get(EvidenceSourceModel, record.id) is None:
            session.add(
                EvidenceSourceModel(
                    id=record.id, title=record.title, excerpt=record.excerpt
                )
            )
            added += 1
    if added:
        session.commit()
    return added
