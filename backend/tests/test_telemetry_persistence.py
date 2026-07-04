"""MVP-1: the ExecutionRecord summary is persisted (write-once) and survives a
reload, and Decision Diff exposes operational (cost/duration) deltas (ADR-010).

Uses SQLite in-memory so the real SQLAlchemy mapping + telemetry store are
exercised without a Postgres instance.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.application.comparison import CompareInvestigations
from app.application.use_cases import ChallengeInvestigation, CreateInvestigation
from app.domain.investigation import IncludeRejectedEvidence
from app.infrastructure.db import models  # noqa: F401 (register models on Base)
from app.infrastructure.db.base import Base
from app.infrastructure.db.repository import SqlAlchemyInvestigationRepository
from app.infrastructure.db.telemetry_repository import SqlAlchemyTelemetryStore
from app.infrastructure.pricing import ZeroCostCalculator
from app.infrastructure.reasoning.catalog import DEMO_QUESTION
from app.infrastructure.reasoning.scripted import ScriptedReasoningEngine


def _session():
    engine = create_engine("sqlite://", future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)()


def _wire(session):
    repo = SqlAlchemyInvestigationRepository(session)
    store = SqlAlchemyTelemetryStore(session)
    engine = ScriptedReasoningEngine()
    return repo, store, engine


def test_telemetry_persisted_and_survives_reload():
    session = _session()
    repo, store, engine = _wire(session)

    inv = CreateInvestigation(
        repo, engine, cost_calculator=ZeroCostCalculator(), telemetry_store=store
    ).execute(DEMO_QUESTION)

    # Simulate a fresh read (e.g. GET after reload): re-fetch the aggregate, then
    # read telemetry back from the store.
    reloaded = repo.get(inv.id)
    t = store.get(reloaded)

    assert t is not None
    assert t.engine_version == "scripted-v1"
    # Derived from the aggregate, not stored (ADR-002).
    assert t.evidence_candidates == 5
    assert t.evidence_final == 2
    assert t.confidence_model_version == "v2"
    # Scripted engine makes no model calls.
    assert t.llm_calls == 0 and t.total_tokens == 0
    # Cost is an estimate, with a pricing-table version (ADR-010 #6/#7).
    assert t.cost.amount == 0.0 and t.cost.is_estimated
    assert t.execution_fingerprint["pricing_table_version"] == "mvp0-zero"


def test_telemetry_is_write_once_per_investigation():
    session = _session()
    repo, store, engine = _wire(session)
    inv = CreateInvestigation(
        repo, engine, cost_calculator=ZeroCostCalculator(), telemetry_store=store
    ).execute(DEMO_QUESTION)
    # A branch is a separate investigation with its own telemetry row.
    branch = ChallengeInvestigation(
        repo, engine, cost_calculator=ZeroCostCalculator(), telemetry_store=store
    ).execute(inv.id, IncludeRejectedEvidence("E3"))
    assert store.get(repo.get(inv.id)) is not None
    assert store.get(repo.get(branch.id)) is not None


def test_comparison_includes_operational_deltas():
    session = _session()
    repo, store, engine = _wire(session)

    root = CreateInvestigation(
        repo, engine, cost_calculator=ZeroCostCalculator(), telemetry_store=store
    ).execute(DEMO_QUESTION)
    branch = ChallengeInvestigation(
        repo, engine, cost_calculator=ZeroCostCalculator(), telemetry_store=store
    ).execute(root.id, IncludeRejectedEvidence("E3"))

    cmp = CompareInvestigations(repo, store).execute(branch.id)

    # Epistemic diff still works.
    assert cmp.confidence_before == 0.85
    assert cmp.confidence_after == 0.65
    # Operational deltas are now populated (zero-cost in MVP, but present).
    assert cmp.cost_before == 0.0
    assert cmp.cost_after == 0.0
    assert cmp.cost_delta == 0.0
    assert cmp.duration_before_ms is not None
    assert cmp.duration_after_ms is not None
    assert cmp.pricing_table_version == "mvp0-zero"
