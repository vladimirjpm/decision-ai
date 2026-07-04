"""Application use-cases: orchestration only, all rules live in the domain."""

from __future__ import annotations

import time

from app.domain.confidence_model import assess_confidence_by_version
from app.domain.investigation import (
    Challenge,
    Conclusion,
    Investigation,
    InvestigationQuestion,
)

from .ports import (
    CostCalculator,
    DocumentStore,
    InvestigationRepository,
    ReasoningEngine,
    ReasoningResult,
    RetrievedChunk,
    Retriever,
    RetrievalTraceStore,
    TelemetryStore,
)
from .retrieval import run_retrieval
from .telemetry import ExecutionOperation, ExecutionRecorder, project_telemetry


def _finalize(
    investigation: Investigation,
    result: ReasoningResult,
    confidence_model_version: str = "v2",
) -> None:
    """Record reasoning, then let the domain compute confidence deterministically.

    The engine proposes evidence + narrative; the confidence number and its
    breakdown come from the domain model, not the engine — so "why X%?" always
    has a real, reproducible explanation. The model version is selectable so old
    runs keep their stored score and new runs can move to v3 (ADR-018).
    """
    assessment = assess_confidence_by_version(confidence_model_version, result.evidence)
    conclusion = Conclusion(
        text=result.conclusion.text,
        supporting_evidence_ids=result.conclusion.supporting_evidence_ids,
        confidence=assessment.score,
        breakdown=assessment.breakdown,
        confidence_model_version=assessment.version,
    )
    investigation.record_reasoning(result.hypotheses, result.evidence, conclusion)
    investigation.complete()


def _retrieve(
    document_store: DocumentStore | None,
    retriever: Retriever | None,
    retrieval_trace_store: RetrievalTraceStore | None,
    top_k: int,
    trace_id: str,
    question_text: str,
) -> tuple[RetrievedChunk, ...]:
    """Run retrieval before reasoning (ADR-017 step 5) and persist the trace.

    trace_id is the investigation/branch id: this is what ties a RetrievalTrace
    to the run it fed, closing the "not yet linked to Investigation.id" gap
    ADR-017 step 2 left open. No-op (empty tuple) when retrieval isn't wired
    or the corpus is empty — keeps the scripted-engine and unit-test paths
    unchanged, and the reasoner falls back to its own catalog either way.
    """
    if document_store is None or retriever is None:
        return ()
    chunks = document_store.list_all_chunks()
    if not chunks:
        return ()
    trace = run_retrieval(
        trace_id=trace_id,
        question=question_text,
        chunks=chunks,
        retriever=retriever,
        top_k=top_k,
    )
    if retrieval_trace_store is not None:
        retrieval_trace_store.add(trace)
    return trace.selected


def _reason_and_record(
    engine: ReasoningEngine,
    recorder: ExecutionRecorder,
    op_type: str,
    question: InvestigationQuestion,
    retrieved_chunks: tuple[RetrievedChunk, ...] = (),
    forced_include: frozenset[str] = frozenset(),
    forced_exclude: frozenset[str] = frozenset(),
    allow_followup: bool = False,
    executed_followups: tuple[str, ...] = (),
) -> ReasoningResult:
    """Run the engine, timing it and recording one span (ADR-010).

    Duration is the orchestrator's concern, not the engine's; the engine only
    reports usage. MVP-0 produces a single root span — a future pipeline records
    a deeper tree through the same recorder.
    """
    start = time.perf_counter()
    result = engine.reason(
        question,
        retrieved_chunks=retrieved_chunks,
        forced_include=forced_include,
        forced_exclude=forced_exclude,
        allow_followup=allow_followup,
        executed_followups=executed_followups,
    )
    elapsed_ms = int((time.perf_counter() - start) * 1000)
    recorder.record(
        ExecutionOperation(
            op_type=op_type,
            component="reasoning_engine",
            component_version=getattr(engine, "version", ""),
            duration_ms=elapsed_ms,
            usage=result.usage,
        )
    )
    return result


def _retrieve_and_reason(
    engine: ReasoningEngine,
    recorder: ExecutionRecorder,
    op_type: str,
    question: InvestigationQuestion,
    document_store: DocumentStore | None,
    retriever: Retriever | None,
    retrieval_trace_store: RetrievalTraceStore | None,
    top_k: int,
    trace_id: str,
    followup_queries_max: int,
    followup_top_k: int,
    forced_include: frozenset[str] = frozenset(),
    forced_exclude: frozenset[str] = frozenset(),
) -> ReasoningResult:
    """Retrieve, reason, and run at most ONE reasoner-driven follow-up round
    (ADR-021).

    The engine is offered the round (allow_followup) only when a budget is
    configured and the corpus produced hop-1 chunks. If it requests follow-up
    queries, each is retrieved through the same Retriever port (its trace is
    persisted as "{trace_id}:followup:{n}"), the chunks are merged (dedup by
    chunk_id, hop-1 wins), and the engine reasons once more — told it must
    conclude. No loop is possible: the second pass cannot request more.
    """
    chunks = _retrieve(
        document_store, retriever, retrieval_trace_store, top_k, trace_id,
        question.text,
    )
    offer_followup = followup_queries_max > 0 and bool(chunks)
    result = _reason_and_record(
        engine, recorder, op_type, question, chunks,
        forced_include, forced_exclude,
        allow_followup=offer_followup,
    )
    if not offer_followup or not result.followup_queries:
        return result

    queries = result.followup_queries[:followup_queries_max]
    merged: dict[str, RetrievedChunk] = {c.chunk_id: c for c in chunks}
    for n, query in enumerate(queries, start=1):
        extra = _retrieve(
            document_store, retriever, retrieval_trace_store, followup_top_k,
            f"{trace_id}:followup:{n}", query,
        )
        for chunk in extra:
            merged.setdefault(chunk.chunk_id, chunk)
    return _reason_and_record(
        engine, recorder, f"{op_type}.followup", question,
        tuple(merged.values()), forced_include, forced_exclude,
        executed_followups=queries,
    )


def _persist_telemetry(
    investigation: Investigation,
    recorder: ExecutionRecorder,
    cost_calculator: CostCalculator | None,
    telemetry_store: TelemetryStore | None,
) -> None:
    """Project and persist the run's ExecutionRecord summary (ADR-010).

    Skipped when no store/calculator is wired (e.g. domain unit tests), so the
    operational concern never gets in the way of testing the decision logic.
    """
    if telemetry_store is None or cost_calculator is None:
        return
    record = recorder.build()
    cost = cost_calculator.estimate(record.total_usage())
    telemetry_store.add(project_telemetry(investigation, record, cost))


class CreateInvestigation:
    def __init__(
        self,
        repo: InvestigationRepository,
        engine: ReasoningEngine,
        recorder: ExecutionRecorder | None = None,
        cost_calculator: CostCalculator | None = None,
        telemetry_store: TelemetryStore | None = None,
        document_store: DocumentStore | None = None,
        retriever: Retriever | None = None,
        retrieval_trace_store: RetrievalTraceStore | None = None,
        retrieval_top_k: int = 5,
        confidence_model_version: str = "v2",
        followup_queries_max: int = 3,
        followup_top_k: int = 4,
    ) -> None:
        self._repo = repo
        self._engine = engine
        # A throwaway recorder by default; persistence happens only when a store
        # and calculator are wired in (the API does; domain tests don't).
        self._recorder = recorder or ExecutionRecorder()
        self._cost_calculator = cost_calculator
        self._telemetry_store = telemetry_store
        self._confidence_model_version = confidence_model_version
        # Retrieval (ADR-017 step 5) is optional the same way telemetry is:
        # unwired in domain/unit tests, wired by the API. document_store=None
        # or retriever=None means the reasoner gets no chunks — the scripted
        # engine ignores them anyway; the real engine falls back to end_turn
        # on an empty candidate set.
        self._document_store = document_store
        self._retriever = retriever
        self._retrieval_trace_store = retrieval_trace_store
        self._retrieval_top_k = retrieval_top_k
        # ADR-021 follow-up round budget; followup_queries_max=0 disables it.
        self._followup_queries_max = followup_queries_max
        self._followup_top_k = followup_top_k

    def execute(self, question: InvestigationQuestion) -> Investigation:
        investigation = Investigation.start(question)
        result = _retrieve_and_reason(
            self._engine,
            self._recorder,
            "investigation.create",
            question,
            self._document_store,
            self._retriever,
            self._retrieval_trace_store,
            self._retrieval_top_k,
            investigation.id,
            self._followup_queries_max,
            self._followup_top_k,
        )
        _finalize(investigation, result, self._confidence_model_version)
        self._repo.add(investigation)
        _persist_telemetry(
            investigation, self._recorder, self._cost_calculator, self._telemetry_store
        )
        return investigation


class ChallengeInvestigation:
    """User challenge -> new branch (ADR-005). The original stays untouched."""

    def __init__(
        self,
        repo: InvestigationRepository,
        engine: ReasoningEngine,
        recorder: ExecutionRecorder | None = None,
        cost_calculator: CostCalculator | None = None,
        telemetry_store: TelemetryStore | None = None,
        document_store: DocumentStore | None = None,
        retriever: Retriever | None = None,
        retrieval_trace_store: RetrievalTraceStore | None = None,
        retrieval_top_k: int = 5,
        confidence_model_version: str = "v2",
        followup_queries_max: int = 3,
        followup_top_k: int = 4,
    ) -> None:
        self._repo = repo
        self._engine = engine
        self._recorder = recorder or ExecutionRecorder()
        self._cost_calculator = cost_calculator
        self._telemetry_store = telemetry_store
        self._document_store = document_store
        self._retriever = retriever
        self._retrieval_trace_store = retrieval_trace_store
        self._retrieval_top_k = retrieval_top_k
        self._confidence_model_version = confidence_model_version
        self._followup_queries_max = followup_queries_max
        self._followup_top_k = followup_top_k

    def execute(
        self, investigation_id: str, challenge: Challenge
    ) -> Investigation:
        original = self._repo.get(investigation_id)
        branch = original.branch(challenge)  # domain validates the challenge
        forced_include, forced_exclude = challenge.directives()
        result = _retrieve_and_reason(
            self._engine,
            self._recorder,
            "investigation.challenge",
            branch.question,
            self._document_store,
            self._retriever,
            self._retrieval_trace_store,
            self._retrieval_top_k,
            branch.id,
            self._followup_queries_max,
            self._followup_top_k,
            forced_include,
            forced_exclude,
        )
        _finalize(branch, result, self._confidence_model_version)
        self._repo.add(branch)
        _persist_telemetry(
            branch, self._recorder, self._cost_calculator, self._telemetry_store
        )
        return branch
