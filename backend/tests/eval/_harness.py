"""Shared machinery for the DecisionAI evaluation suite (see README.md).

Deterministic, offline: real ingestion + real LexicalRetriever + a FAKE reasoner
whose evidence is built from the *actually retrieved* chunks. No network, no API
key, no Postgres (SQLite in-memory). This backs levels 1-2; the real-LLM level 3
lives in run_semantic_eval.py (manual, not imported here).

Why a fake reasoner instead of no reasoner: levels 1-2 protect the *contract and
retrieval*, which must stay stable regardless of what the model says. Feeding the
retrieved chunk_ids back as evidence exercises the real provenance mapping
(engine -> aggregate -> repository round-trip -> API projection) — the exact path
where the provenance fields were being dropped.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import yaml
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.schemas import InvestigationOut
from app.application.use_cases import CreateInvestigation
from app.domain.investigation import Investigation, InvestigationQuestion
from app.infrastructure.db import models  # noqa: F401 (register models on Base)
from app.infrastructure.db.base import Base
from app.infrastructure.db.document_store import SqlAlchemyDocumentStore
from app.infrastructure.db.repository import SqlAlchemyInvestigationRepository
from app.infrastructure.embedding.fastembed_embedder import FastEmbedEmbedder
from app.infrastructure.ingestion.service import ingest_pdf
from app.infrastructure.reasoning.llm import LlmReasoningEngine
from app.infrastructure.retrieval.embedding_retriever import EmbeddingRetriever
from app.infrastructure.retrieval.lexical_retriever import LexicalRetriever

EVAL_DIR = Path(__file__).parent
CORPUS_DIR = EVAL_DIR / "corpus"
SPEC_PATH = EVAL_DIR / "eval_spec.yaml"

# Deterministic relevances so the confidence model moves off its neutral prior
# in a stable way — decoupled from the raw cosine score (which is a level-2
# concern, not a contract concern).
_ACCEPT_RELEVANCE = 0.9
_REJECT_RELEVANCE = 0.15
_ACCEPT_N = 3


@dataclass(frozen=True)
class EvalCase:
    id: str
    question: str
    kind: str
    retrieval: dict
    structure: dict
    semantic: dict
    paraphrases: tuple[str, ...] = ()


def load_spec() -> tuple[dict, list[EvalCase]]:
    data = yaml.safe_load(SPEC_PATH.read_text(encoding="utf-8"))
    cases = [
        EvalCase(
            id=c["id"],
            question=c["question"],
            kind=c.get("kind", ""),
            retrieval=c.get("retrieval") or {},
            structure=c.get("structure") or {},
            semantic=c.get("semantic") or {},
            paraphrases=tuple(c.get("paraphrases") or ()),
        )
        for c in data["cases"]
    ]
    return data, cases


_EMBEDDER = None


def embedder() -> FastEmbedEmbedder:
    """One shared embedder for the whole eval run — the ONNX model loads once.
    Offline after the first download (cached under ~/.cache/decisionai)."""
    global _EMBEDDER
    if _EMBEDDER is None:
        _EMBEDDER = FastEmbedEmbedder()
    return _EMBEDDER


def ingested_store(embed: bool = False) -> tuple[object, SqlAlchemyDocumentStore]:
    """Fresh in-memory SQLite with the fixture corpus ingested. The engine has
    every table (create_all off current models), so the same session also backs
    the investigation repository — no migration needed for SQLite.

    embed=True stores real embeddings at ingest (level 2, retrieval quality);
    the default keeps ingestion embedder-free (level 1 only checks the
    provenance contract, which is retriever-agnostic — no model needed)."""
    data, _ = load_spec()
    engine = create_engine("sqlite://", future=True)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    store = SqlAlchemyDocumentStore(session)
    emb = embedder() if embed else None
    for doc in data["corpus"]:
        ingest_pdf(CORPUS_DIR / doc["file"], doc["id"], doc["title"], store, embedder=emb)
    return session, store


def selected_chunks(store: SqlAlchemyDocumentStore, question: str, top_k: int):
    """Reproduce exactly what CreateInvestigation feeds the reasoner — the
    production retriever (semantic embeddings), not the lexical placeholder."""
    ranked = EmbeddingRetriever(embedder()).retrieve(question, store.list_all_chunks())
    return ranked[:top_k]


def _fake_payload(question: str, chunks) -> dict:
    evidence = []
    for i, c in enumerate(chunks):
        accepted = i < _ACCEPT_N
        evidence.append(
            {
                "chunk_id": c.chunk_id,
                "verdict": "accepted" if accepted else "rejected",
                "reason": (
                    "Supports the question." if accepted else "Off-topic for the question."
                ),
                "relevance": _ACCEPT_RELEVANCE if accepted else _REJECT_RELEVANCE,
                "relevance_rationale": "Deterministic eval fixture.",
                "hypothesis_id": "H1",
                "excerpt": c.text.strip()[:160],
            }
        )
    supporting = [e["chunk_id"] for e in evidence if e["verdict"] == "accepted"]
    return {
        "hypotheses": [{"id": "H1", "statement": f"Answer to: {question}"}],
        "evidence": evidence,
        "verdict": f"Synthetic verdict for: {question}",
        "supporting_chunk_ids": supporting,
    }


# --- fake anthropic client (same shape as tests/test_phase5_pipeline.py) ------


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


def run_offline_investigation(
    case: EvalCase, top_k: int
) -> tuple[Investigation, Investigation, InvestigationOut]:
    """Full offline pipeline for one case. Returns the fresh aggregate, the same
    aggregate read back through the repository (round-trip), and its API
    projection — the three layers where provenance can be lost.

    Level 1 is a retriever-agnostic *contract* test (provenance survives
    engine -> aggregate -> repo -> API), so it stays hermetic on the lexical
    retriever: no ONNX model, no network. The one invariant that MUST hold is
    that the fake payload's chunk_ids come from the SAME retriever the use-case
    runs internally — otherwise the engine can't resolve document_id/page from
    chunks it never saw. Level 2 (test_retrieval) is where the real semantic
    retriever is exercised."""
    session, store = ingested_store()
    retriever = LexicalRetriever()
    chunks = retriever.retrieve(case.question, store.list_all_chunks())[:top_k]
    engine = LlmReasoningEngine(client=_FakeClient(_fake_payload(case.question, chunks)))
    repo = SqlAlchemyInvestigationRepository(session)
    use_case = CreateInvestigation(
        repo,
        engine,
        document_store=store,
        retriever=retriever,
        retrieval_trace_store=None,
        retrieval_top_k=top_k,
    )
    inv = use_case.execute(InvestigationQuestion(text=case.question))
    readback = repo.get(inv.id)
    projection = InvestigationOut.from_domain(readback, None)
    return inv, readback, projection
