"""ADR-017 step 5: full pipeline wired end to end — ingest -> retrieve ->
LlmReasoningEngine (fake client, no network) -> CreateInvestigation -> domain
confidence. No API key or Postgres needed: SQLite in-memory for the document/
retrieval-trace stores, InMemoryInvestigationRepository for investigations.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.application.use_cases import ChallengeInvestigation, CreateInvestigation
from app.domain.investigation import EvidenceVerdict, ExcludeEvidence, InvestigationQuestion
from app.infrastructure.db import models  # noqa: F401 (register models on Base)
from app.infrastructure.db.base import Base
from app.infrastructure.db.document_store import SqlAlchemyDocumentStore
from app.infrastructure.db.retrieval_trace_repository import (
    SqlAlchemyRetrievalTraceStore,
)
from app.infrastructure.ingestion.service import ingest_pdf
from app.infrastructure.memory_repository import InMemoryInvestigationRepository
from app.infrastructure.reasoning.llm import LlmReasoningEngine
from app.infrastructure.retrieval.lexical_retriever import LexicalRetriever

FIXTURE_PDF = Path(__file__).parent / "fixtures" / "sample.pdf"


def _session():
    engine = create_engine("sqlite://", future=True)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)()


# --- fake anthropic client (same shape as test_llm_reasoning.py) ----------


@dataclass
class _Block:
    type: str
    text: str


@dataclass
class _Usage:
    input_tokens: int
    output_tokens: int


@dataclass
class _Response:
    content: list
    usage: _Usage


class _FakeMessages:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def create(self, **kwargs) -> _Response:
        return _Response(
            content=[_Block("text", json.dumps(self._payload))],
            usage=_Usage(input_tokens=800, output_tokens=200),
        )


class _FakeClient:
    def __init__(self, payload: dict) -> None:
        self.messages = _FakeMessages(payload)


_CANNED_VERDICT = {
    "hypotheses": [{"id": "H1", "statement": "AI regulation risk is material."}],
    "evidence": [
        {
            "chunk_id": "acme-2023-10k:p1:c1",
            "verdict": "accepted",
            "reason": "States material AI regulation risk directly.",
            "relevance": 0.9,
            "relevance_rationale": "Primary filing, explicit statement.",
            "hypothesis_id": "H1",
            "excerpt": "material AI regulation risk",
        },
        {
            "chunk_id": "acme-2023-10k:p2:c1",
            "verdict": "rejected",
            "reason": "About legal proceedings generally, not AI regulation.",
            "relevance": 0.1,
            "relevance_rationale": "Off-topic relative to the question.",
            "hypothesis_id": "H1",
            "excerpt": "No material legal proceedings",
        },
    ],
    "verdict": "AI regulation risk is material for Acme Corp.",
    "supporting_chunk_ids": ["acme-2023-10k:p1:c1"],
}


def _wire(payload: dict = _CANNED_VERDICT):
    session = _session()
    doc_store = SqlAlchemyDocumentStore(session)
    trace_store = SqlAlchemyRetrievalTraceStore(session)
    ingest_pdf(FIXTURE_PDF, "acme-2023-10k", "Acme Corp 10-K 2023", doc_store)
    repo = InMemoryInvestigationRepository()
    engine = LlmReasoningEngine(client=_FakeClient(payload))
    return repo, engine, doc_store, trace_store


def test_create_investigation_retrieves_real_chunks_and_completes():
    repo, engine, doc_store, trace_store = _wire()

    use_case = CreateInvestigation(
        repo,
        engine,
        document_store=doc_store,
        retriever=LexicalRetriever(),
        retrieval_trace_store=trace_store,
        retrieval_top_k=2,
    )
    inv = use_case.execute(
        InvestigationQuestion(text="Does Acme face material AI regulation risk?")
    )

    assert inv.status.value == "completed"
    by_id = {e.source_id: e for e in inv.evidence}
    assert by_id["acme-2023-10k:p1:c1"].verdict is EvidenceVerdict.ACCEPTED
    assert by_id["acme-2023-10k:p1:c1"].document_id == "acme-2023-10k"
    assert by_id["acme-2023-10k:p2:c1"].verdict is EvidenceVerdict.REJECTED
    # Confidence is the domain model's number, not the engine's neutral prior —
    # the whole point of _finalize (ADR-007).
    assert inv.conclusion.confidence.value != 0.50
    assert inv.conclusion.confidence_model_version


def test_retrieval_trace_persisted_and_linked_to_investigation_id():
    repo, engine, doc_store, trace_store = _wire()
    use_case = CreateInvestigation(
        repo,
        engine,
        document_store=doc_store,
        retriever=LexicalRetriever(),
        retrieval_trace_store=trace_store,
        retrieval_top_k=2,
    )
    inv = use_case.execute(InvestigationQuestion(text="AI regulation risk?"))

    trace = trace_store.get(inv.id)
    assert trace is not None
    assert trace.question == "AI regulation risk?"
    assert len(trace.candidates) == 2  # both fixture chunks scored
    assert len(trace.selected) <= 2


def test_no_document_store_falls_back_to_empty_chunks():
    # Retrieval unwired (document_store=None) -> engine still runs, just with
    # no chunks. Scripted-engine callers already rely on this default.
    repo = InMemoryInvestigationRepository()
    engine = LlmReasoningEngine(client=_FakeClient(_CANNED_VERDICT))
    inv = CreateInvestigation(repo, engine).execute(
        InvestigationQuestion(text="q")
    )
    assert inv.status.value == "completed"


def test_challenge_reruns_retrieval_on_the_branch():
    repo, engine, doc_store, trace_store = _wire()
    create = CreateInvestigation(
        repo,
        engine,
        document_store=doc_store,
        retriever=LexicalRetriever(),
        retrieval_trace_store=trace_store,
        retrieval_top_k=2,
    )
    original = create.execute(
        InvestigationQuestion(text="Does Acme face material AI regulation risk?")
    )

    challenge_engine = LlmReasoningEngine(client=_FakeClient(_CANNED_VERDICT))
    challenge = ChallengeInvestigation(
        repo,
        challenge_engine,
        document_store=doc_store,
        retriever=LexicalRetriever(),
        retrieval_trace_store=trace_store,
        retrieval_top_k=2,
    )
    branch = challenge.execute(
        original.id, ExcludeEvidence("acme-2023-10k:p1:c1")
    )

    assert branch.parent_id == original.id
    # A distinct trace was persisted for the branch, keyed by branch.id.
    branch_trace = trace_store.get(branch.id)
    assert branch_trace is not None
    assert branch_trace.trace_id != trace_store.get(original.id).trace_id
