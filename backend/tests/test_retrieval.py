"""ADR-017 step 2: minimal retrieval trace — lexical retriever (pure) +
run_retrieval orchestration + trace persistence.

Uses SQLite in-memory for the store, same pattern as test_telemetry_persistence.py.
"""

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.application.retrieval import run_retrieval
from app.infrastructure.db import models  # noqa: F401 (register models on Base)
from app.infrastructure.db.base import Base
from app.infrastructure.db.document_store import SqlAlchemyDocumentStore
from app.infrastructure.db.retrieval_trace_repository import (
    SqlAlchemyRetrievalTraceStore,
)
from app.infrastructure.ingestion.service import ingest_pdf
from app.infrastructure.retrieval.lexical_retriever import LexicalRetriever

FIXTURE_PDF = Path(__file__).parent / "fixtures" / "sample.pdf"


def _session():
    engine = create_engine("sqlite://", future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)()


# --- lexical retriever: pure scoring logic ----------------------------------


def test_retriever_ranks_more_relevant_chunk_higher():
    from app.application.ports import IngestedChunk

    chunks = (
        IngestedChunk("d1", "d1:p1:c1", 1, 1, "We face material AI regulation risk."),
        IngestedChunk("d1", "d1:p2:c1", 2, 1, "No material legal proceedings are pending."),
    )
    retriever = LexicalRetriever()

    ranked = retriever.retrieve("What AI regulation risk exists?", chunks)

    assert len(ranked) == 2
    assert ranked[0].chunk_id == "d1:p1:c1"
    assert ranked[0].score > ranked[1].score


def test_retriever_scores_zero_for_no_overlap():
    from app.application.ports import IngestedChunk

    chunks = (IngestedChunk("d1", "d1:p1:c1", 1, 1, "completely unrelated banana text"),)
    retriever = LexicalRetriever()

    ranked = retriever.retrieve("AI regulation risk", chunks)

    assert ranked[0].score == 0.0


# --- run_retrieval: orchestration, pure -------------------------------------


def test_run_retrieval_selects_top_k_from_all_candidates():
    session = _session()
    store = SqlAlchemyDocumentStore(session)
    chunks = ingest_pdf(FIXTURE_PDF, "acme-2023-10k", "Acme Corp 10-K 2023", store)

    trace = run_retrieval(
        trace_id="trace-1",
        question="What AI regulation risk does Acme face?",
        chunks=chunks,
        retriever=LexicalRetriever(),
        top_k=1,
    )

    assert trace.retrieval_strategy_version == "lexical-tf-cosine-v1"
    assert len(trace.candidates) == len(chunks)
    assert len(trace.selected) == 1
    assert trace.selected[0] == trace.candidates[0]  # top-ranked
    assert "AI regulation" in trace.selected[0].text


# --- full pipeline: ingest -> retrieve -> persist -> read back -------------


def test_retrieval_trace_persists_and_reloads():
    session = _session()
    doc_store = SqlAlchemyDocumentStore(session)
    trace_store = SqlAlchemyRetrievalTraceStore(session)
    chunks = ingest_pdf(FIXTURE_PDF, "acme-2023-10k", "Acme Corp 10-K 2023", doc_store)

    trace = run_retrieval(
        trace_id="trace-2",
        question="AI regulation risk",
        chunks=chunks,
        retriever=LexicalRetriever(),
        top_k=2,
    )
    trace_store.add(trace)

    reloaded = trace_store.get("trace-2")
    assert reloaded is not None
    assert reloaded.question == trace.question
    assert reloaded.retrieval_strategy_version == trace.retrieval_strategy_version
    assert reloaded.candidates == trace.candidates
    assert reloaded.selected == trace.selected


def test_retrieval_trace_get_missing_returns_none():
    session = _session()
    trace_store = SqlAlchemyRetrievalTraceStore(session)

    assert trace_store.get("does-not-exist") is None
