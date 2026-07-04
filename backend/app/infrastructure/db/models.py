"""Relational schema for the Investigation aggregate.

A real normalised schema (not a JSON blob): the aggregate is persisted across
investigations / hypotheses / evidence / conclusions / conclusion_support, with
evidence_sources as the shared catalog an EvidenceRef points at (ADR-003).
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from .base import Base


class EvidenceSourceModel(Base):
    """Canonical catalog of sources. Ingested once, referenced many times."""

    __tablename__ = "evidence_sources"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(512))
    excerpt: Mapped[str] = mapped_column(Text)


class InvestigationModel(Base):
    __tablename__ = "investigations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    parent_id: Mapped[Optional[str]] = mapped_column(
        String(32), ForeignKey("investigations.id"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(16))
    question_text: Mapped[str] = mapped_column(Text)
    assumptions: Mapped[list] = mapped_column(JSON, default=list)
    constraints: Mapped[list] = mapped_column(JSON, default=list)
    challenge_description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    hypotheses: Mapped[list["HypothesisModel"]] = relationship(
        back_populates="investigation",
        cascade="all, delete-orphan",
        order_by="HypothesisModel.position",
    )
    evidence: Mapped[list["EvidenceModel"]] = relationship(
        back_populates="investigation", cascade="all, delete-orphan"
    )
    conclusion: Mapped[Optional["ConclusionModel"]] = relationship(
        back_populates="investigation",
        cascade="all, delete-orphan",
        uselist=False,
    )


class HypothesisModel(Base):
    __tablename__ = "hypotheses"

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    investigation_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("investigations.id"), index=True
    )
    hyp_id: Mapped[str] = mapped_column(String(64))
    statement: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer, default=0)

    investigation: Mapped["InvestigationModel"] = relationship(
        back_populates="hypotheses"
    )


class EvidenceModel(Base):
    __tablename__ = "evidence"
    __table_args__ = (
        UniqueConstraint("investigation_id", "source_id", name="uq_evidence_inv_source"),
    )

    pk: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    investigation_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("investigations.id"), index=True
    )
    source_id: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(512))
    excerpt: Mapped[str] = mapped_column(Text)
    verdict: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(Text)
    relevance: Mapped[float] = mapped_column(Float)
    relevance_rationale: Mapped[str] = mapped_column(Text, default="", server_default="")
    # PDF-backed provenance (ADR-017). Empty/NULL for scripted evidence and for
    # rows created before migration 0006.
    document_id: Mapped[str] = mapped_column(String(64), default="", server_default="")
    page: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    chunk_id: Mapped[str] = mapped_column(String(128), default="", server_default="")
    hypothesis_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # Engine-proposed source-authority label (ADR-022); "" = unknown / pre-v4.
    source_authority: Mapped[str] = mapped_column(
        String(32), default="", server_default=""
    )
    # Epistemic-role taxonomy (ADR-023 Phase 1); "" = not recorded (pre-ADR-023).
    role: Mapped[str] = mapped_column(String(32), default="", server_default="")
    comparison_group: Mapped[str] = mapped_column(
        String(128), default="", server_default=""
    )
    comparison_direction: Mapped[str] = mapped_column(
        String(16), default="", server_default=""
    )

    investigation: Mapped["InvestigationModel"] = relationship(
        back_populates="evidence"
    )


class ConclusionModel(Base):
    __tablename__ = "conclusions"

    investigation_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("investigations.id"), primary_key=True
    )
    text: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float)
    confidence_model_version: Mapped[str] = mapped_column(
        String(32), default="", server_default=""
    )
    breakdown: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")

    investigation: Mapped["InvestigationModel"] = relationship(
        back_populates="conclusion"
    )
    support: Mapped[list["ConclusionSupportModel"]] = relationship(
        back_populates="conclusion", cascade="all, delete-orphan"
    )


class ConclusionSupportModel(Base):
    """Which evidence ids support a conclusion (traceability, ADR-001)."""

    __tablename__ = "conclusion_support"

    conclusion_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("conclusions.investigation_id"), primary_key=True
    )
    evidence_source_id: Mapped[str] = mapped_column(String(64), primary_key=True)

    conclusion: Mapped["ConclusionModel"] = relationship(back_populates="support")


class DocumentModel(Base):
    """An ingested PDF (ADR-017 step 1). Chunks reference it by document_id."""

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ChunkModel(Base):
    """One chunk of an ingested document (ADR-017 step 1).

    document_id + page + chunk boundary + text, plus an optional precomputed
    ``embedding`` (migration 0009) — the semantic-retrieval extension. The
    vector is stored as a JSON array of floats: read whole per chunk, never
    queried by element, so a JSON column beats a normalised vector table at
    this corpus size (brute-force cosine in Python, ADR-017). NULL for chunks
    ingested without an embedder; the backfill script fills them.
    """

    __tablename__ = "chunks"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    document_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("documents.id"), index=True
    )
    page: Mapped[int] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)


class RetrievalTraceModel(Base):
    """Persisted RetrievalTrace (ADR-017 step 2).

    Write-once, keyed by trace_id — not yet a foreign key to investigations
    (that linkage lands in ADR-017 step 5). candidates/selected are stored as
    JSON (list of RetrievedChunk-shaped dicts): they are read as a whole per
    trace, never queried by field, so a normalised child table would add
    schema without a use (ADR-002 style — don't store what you don't query).
    """

    __tablename__ = "retrieval_traces"

    trace_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    question: Mapped[str] = mapped_column(Text)
    retrieval_strategy_version: Mapped[str] = mapped_column(String(64))
    candidates: Mapped[list] = mapped_column(JSON, default=list)
    selected: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class InvestigationTelemetryModel(Base):
    """Operational explainability for one run (ADR-010).

    Owned by an investigation (1:1, keyed by id) but NOT part of the aggregate —
    Investigation stays the root (ADR-001). Write-once / immutable, consistent
    with ADR-004. Only non-reproducible execution facts are stored; evidence
    counts and confidence_model_version are re-derived from the aggregate on read
    (derivable -> not stored, ADR-002). Monetary cost is a cached projection
    (usage x pricing table), re-computable, never a billing fact (ADR-010 #6/#7).
    """

    __tablename__ = "investigation_telemetry"

    investigation_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("investigations.id"), primary_key=True
    )
    duration_ms: Mapped[int] = mapped_column(Integer)
    engine_version: Mapped[str] = mapped_column(String(64))
    llm_calls: Mapped[int] = mapped_column(Integer, default=0)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    embedding_calls: Mapped[int] = mapped_column(Integer, default=0)
    retrieval_calls: Mapped[int] = mapped_column(Integer, default=0)
    chunks_retrieved: Mapped[int] = mapped_column(Integer, default=0)
    cache_hits: Mapped[int] = mapped_column(Integer, default=0)
    cache_misses: Mapped[int] = mapped_column(Integer, default=0)
    cost_amount: Mapped[float] = mapped_column(Float, default=0.0)
    cost_currency: Mapped[str] = mapped_column(String(8), default="USD")
    pricing_table_version: Mapped[str] = mapped_column(String(32), default="")
    execution_fingerprint: Mapped[dict] = mapped_column(JSON, default=dict)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
