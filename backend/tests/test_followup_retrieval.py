"""ADR-021: reasoner-driven follow-up retrieval — orchestration loop mechanics.

Pure unit tests, no network and no DB: fake engine / retriever / stores pin
the contract between the use-case loop and the ports — when the follow-up
round is offered, how queries are capped, how chunks merge, and what gets
persisted where. The LLM half (does the real reasoner emit good queries?) is
level 3 of the eval suite, not this file.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.application.ports import (
    IngestedChunk,
    ReasoningResult,
    RetrievalTrace,
    RetrievedChunk,
)
from app.application.telemetry import ExecutionRecorder
from app.application.use_cases import CreateInvestigation
from app.domain.investigation import (
    Conclusion,
    Confidence,
    EvidenceRef,
    EvidenceVerdict,
    Hypothesis,
    InvestigationQuestion,
)
from app.infrastructure.memory_repository import InMemoryInvestigationRepository

REGISTER_CHUNK = IngestedChunk("register", "register:p1:c1", 1, 0,
                               "Project Helios flight-control vendor is Cobalt Systems.")
NEWS_CHUNK = IngestedChunk("news", "news:p1:c1", 1, 0,
                           "Cobalt Systems ISO 27001 certification lapsed in May.")


class FakeDocumentStore:
    def __init__(self, chunks: tuple[IngestedChunk, ...]) -> None:
        self._chunks = chunks

    def list_all_chunks(self) -> tuple[IngestedChunk, ...]:
        return self._chunks


class FakeRetriever:
    """Ranks by a scripted query -> chunk_id table (1.0 for listed, 0.0 rest)."""

    version = "fake-retriever-v1"

    def __init__(self, ranking: dict[str, list[str]]) -> None:
        self._ranking = ranking

    def retrieve(self, question: str, chunks) -> tuple[RetrievedChunk, ...]:
        wanted = self._ranking.get(question, [])
        scored = [
            RetrievedChunk(c.document_id, c.page, c.chunk_id, c.text,
                           1.0 if c.chunk_id in wanted else 0.0)
            for c in chunks
        ]
        return tuple(sorted(scored, key=lambda c: c.score, reverse=True))


class DictTraceStore:
    def __init__(self) -> None:
        self.traces: dict[str, RetrievalTrace] = {}

    def add(self, trace: RetrievalTrace) -> None:
        self.traces[trace.trace_id] = trace

    def get(self, trace_id: str) -> RetrievalTrace | None:
        return self.traces.get(trace_id)


def _ev(chunk_id: str) -> EvidenceRef:
    return EvidenceRef(
        source_id=chunk_id, title=chunk_id, excerpt="…",
        verdict=EvidenceVerdict.ACCEPTED, reason="supports the conclusion",
        relevance=0.9, relevance_rationale="on-topic",
        document_id=chunk_id.split(":")[0], page=1, chunk_id=chunk_id,
        hypothesis_id="H1",
    )


def _result(evidence_ids: list[str], followup_queries: tuple[str, ...] = ()) -> ReasoningResult:
    return ReasoningResult(
        hypotheses=(Hypothesis("H1", "The vendor meets the requirement."),),
        evidence=tuple(_ev(cid) for cid in evidence_ids),
        conclusion=Conclusion(
            text="No, the certification lapsed.",
            supporting_evidence_ids=tuple(evidence_ids),
            confidence=Confidence(0.5),
        ),
        followup_queries=followup_queries,
    )


@dataclass
class _Call:
    chunk_ids: tuple[str, ...]
    allow_followup: bool
    executed_followups: tuple[str, ...]


@dataclass
class FakeEngine:
    """Returns queued results, recording how each call was made."""

    results: list[ReasoningResult]
    version: str = "fake-engine-v1"
    calls: list[_Call] = field(default_factory=list)

    def reason(self, question, retrieved_chunks=(), forced_include=frozenset(),
               forced_exclude=frozenset(), allow_followup=False,
               executed_followups=()) -> ReasoningResult:
        self.calls.append(_Call(
            tuple(c.chunk_id for c in retrieved_chunks),
            allow_followup, tuple(executed_followups),
        ))
        return self.results[len(self.calls) - 1]


QUESTION = InvestigationQuestion(
    text="Does the Helios vendor meet the certification requirement?"
)
_RANKING = {
    QUESTION.text: ["register:p1:c1"],
    "Cobalt Systems certification status": ["news:p1:c1"],
}


def _wire(engine, followup_queries_max=3, with_corpus=True):
    traces = DictTraceStore()
    recorder = ExecutionRecorder()
    use_case = CreateInvestigation(
        InMemoryInvestigationRepository(),
        engine,
        recorder=recorder,
        document_store=FakeDocumentStore((REGISTER_CHUNK, NEWS_CHUNK)) if with_corpus else None,
        retriever=FakeRetriever(_RANKING) if with_corpus else None,
        retrieval_trace_store=traces,
        retrieval_top_k=1,
        followup_queries_max=followup_queries_max,
        followup_top_k=1,
    )
    return use_case, traces, recorder


def test_followup_round_merges_chunks_and_reasons_twice():
    engine = FakeEngine(results=[
        _result(["register:p1:c1"], followup_queries=("Cobalt Systems certification status",)),
        _result(["register:p1:c1", "news:p1:c1"]),
    ])
    use_case, traces, recorder = _wire(engine)

    inv = use_case.execute(QUESTION)

    assert inv.status.value == "completed"
    assert {e.chunk_id for e in inv.evidence} == {"register:p1:c1", "news:p1:c1"}
    # Pass 1: offered the round, hop-1 chunks only. Pass 2: told to conclude,
    # sees the deduplicated union.
    first, second = engine.calls
    assert first.allow_followup and first.executed_followups == ()
    assert first.chunk_ids == ("register:p1:c1",)
    assert not second.allow_followup
    assert second.executed_followups == ("Cobalt Systems certification status",)
    assert set(second.chunk_ids) == {"register:p1:c1", "news:p1:c1"}
    # One trace per retrieval run: hop-1 keyed by the investigation id,
    # follow-ups keyed by a derived id (no schema change, ADR-021).
    assert traces.get(inv.id) is not None
    followup_trace = traces.get(f"{inv.id}:followup:1")
    assert followup_trace is not None
    assert followup_trace.question == "Cobalt Systems certification status"
    # Both reasoning passes are attributable spans (ADR-010).
    ops = [op.op_type for op in recorder.build().operations]
    assert ops == ["investigation.create", "investigation.create.followup"]


def test_no_followup_requested_is_single_pass():
    engine = FakeEngine(results=[_result(["register:p1:c1"])])
    use_case, traces, recorder = _wire(engine)

    inv = use_case.execute(QUESTION)

    assert len(engine.calls) == 1
    assert engine.calls[0].allow_followup
    assert traces.get(f"{inv.id}:followup:1") is None
    assert [op.op_type for op in recorder.build().operations] == ["investigation.create"]


def test_budget_zero_never_offers_and_ignores_requests():
    # Even if the engine returns queries, followup_queries_max=0 means the
    # round was never offered — its first-pass conclusion is final.
    engine = FakeEngine(results=[
        _result(["register:p1:c1"], followup_queries=("Cobalt Systems certification status",)),
    ])
    use_case, traces, _ = _wire(engine, followup_queries_max=0)

    inv = use_case.execute(QUESTION)

    assert len(engine.calls) == 1
    assert not engine.calls[0].allow_followup
    assert traces.get(f"{inv.id}:followup:1") is None


def test_followup_queries_are_capped():
    engine = FakeEngine(results=[
        _result(["register:p1:c1"], followup_queries=(
            "Cobalt Systems certification status", "query two", "query three",
        )),
        _result(["register:p1:c1", "news:p1:c1"]),
    ])
    use_case, traces, _ = _wire(engine, followup_queries_max=2)

    inv = use_case.execute(QUESTION)

    assert engine.calls[1].executed_followups == (
        "Cobalt Systems certification status", "query two",
    )
    assert traces.get(f"{inv.id}:followup:1") is not None
    assert traces.get(f"{inv.id}:followup:2") is not None
    assert traces.get(f"{inv.id}:followup:3") is None


def test_no_corpus_means_no_offer():
    # Retrieval unwired -> no chunks -> the round is not offered (nothing to
    # follow up on), matching the pre-ADR-021 behaviour exactly.
    engine = FakeEngine(results=[_result(["register:p1:c1"])])
    use_case, _, _ = _wire(engine, with_corpus=False)

    use_case.execute(QUESTION)

    assert len(engine.calls) == 1
    assert not engine.calls[0].allow_followup
