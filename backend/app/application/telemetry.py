"""Execution Record and its telemetry projection (ADR-010).

Operational explainability: the immutable, post-factum record of what an
investigation run actually did, plus the summary projection the API (and, later,
Decision Diff) consumes. The domain ``Investigation`` aggregate is untouched —
everything here lives in the application layer and is owned by an investigation
only by id (ADR-001 stands).

MVP-0: a run is a single root operation; the scripted engine reports no token
usage and cost is zero. The span-tree shape and the projection are already in
place so a future multi-agent pipeline (ADR-011) and a real pricing table drop
in without reshaping anything — a single engine is simply a one-node tree.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.investigation import Investigation


# --- provider-neutral usage (reported by infrastructure adapters) ---------
# Raw counts only — never dollars (ADR-010 #9). Cost is derived elsewhere.


@dataclass(frozen=True)
class ModelUsage:
    """Per-model line item. One run may touch several models."""

    model_name: str
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True)
class RetrievalUsage:
    embedding_calls: int = 0
    retrieval_calls: int = 0
    chunks_retrieved: int = 0
    cache_hits: int = 0
    cache_misses: int = 0


@dataclass(frozen=True)
class UsageReport:
    """What an engine reports back through the ReasoningEngine port."""

    models: tuple[ModelUsage, ...] = ()
    retrieval: RetrievalUsage = RetrievalUsage()


# --- cost: a cached projection, never a billing fact (ADR-010 #6/#7) ------


@dataclass(frozen=True)
class CostEstimate:
    amount: float
    currency: str
    pricing_table_version: str
    is_estimated: bool = True


# --- execution record (span tree) -----------------------------------------


@dataclass(frozen=True)
class ExecutionOperation:
    """One span. MVP-0 emits a single root; ``parent_id`` enables a future tree
    (multi-agent / retries / parallel steps) without changing the format."""

    op_type: str
    component: str  # engine / agent name
    component_version: str
    duration_ms: int
    usage: UsageReport = UsageReport()
    parent_id: str | None = None


@dataclass(frozen=True)
class ExecutionRecord:
    """Immutable, post-factum record of a single investigation run."""

    operations: tuple[ExecutionOperation, ...]

    @property
    def duration_ms(self) -> int:
        # Wall-clock of the root operation. NOTE: for a future parallel tree this
        # is deliberately NOT the sum of span durations (ADR-010): cost
        # aggregates, wall-clock time does not.
        return max((op.duration_ms for op in self.operations), default=0)

    def total_usage(self) -> UsageReport:
        models = tuple(m for op in self.operations for m in op.usage.models)
        r = [op.usage.retrieval for op in self.operations]
        retrieval = RetrievalUsage(
            embedding_calls=sum(x.embedding_calls for x in r),
            retrieval_calls=sum(x.retrieval_calls for x in r),
            chunks_retrieved=sum(x.chunks_retrieved for x in r),
            cache_hits=sum(x.cache_hits for x in r),
            cache_misses=sum(x.cache_misses for x in r),
        )
        return UsageReport(models=models, retrieval=retrieval)


class ExecutionRecorder:
    """Accumulator the orchestration writes spans into (ADR-010).

    Passed down the (currently one-level) call tree; ``build`` freezes it into an
    immutable ``ExecutionRecord``. Callers that don't care about telemetry (e.g.
    unit tests) simply never read it, so they pay nothing.
    """

    def __init__(self) -> None:
        self._ops: list[ExecutionOperation] = []

    def record(self, op: ExecutionOperation) -> None:
        self._ops.append(op)

    def build(self) -> ExecutionRecord:
        return ExecutionRecord(operations=tuple(self._ops))


# --- telemetry projection (what the API / Decision Diff consume) ----------


@dataclass(frozen=True)
class InvestigationTelemetry:
    investigation_id: str
    duration_ms: int
    engine_version: str
    confidence_model_version: str
    # Derived from the aggregate, not stored (ADR-002).
    evidence_candidates: int
    evidence_final: int
    # Aggregated usage facts.
    llm_calls: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    embedding_calls: int
    retrieval_calls: int
    chunks_retrieved: int
    cache_hits: int
    cache_misses: int
    # Cost projection (estimated; ADR-010 #6/#7).
    cost: CostEstimate
    # Provenance bag — one slot, no column-per-version churn (ADR-010 #8).
    execution_fingerprint: dict[str, str]


def project_telemetry(
    investigation: Investigation,
    record: ExecutionRecord,
    cost: CostEstimate,
) -> InvestigationTelemetry:
    """Project an ExecutionRecord (+ investigation + cost) into telemetry.

    Evidence counts come from the aggregate (derivable → generated, not stored);
    everything else comes from the recorded run.
    """
    usage = record.total_usage()
    llm_calls = sum(m.calls for m in usage.models)
    input_tokens = sum(m.input_tokens for m in usage.models)
    output_tokens = sum(m.output_tokens for m in usage.models)
    r = usage.retrieval

    engine_version = next((op.component_version for op in record.operations), "")
    confidence_model_version = (
        investigation.conclusion.confidence_model_version
        if investigation.conclusion is not None
        else ""
    )

    return InvestigationTelemetry(
        investigation_id=investigation.id,
        duration_ms=record.duration_ms,
        engine_version=engine_version,
        confidence_model_version=confidence_model_version,
        evidence_candidates=len(investigation.evidence),
        evidence_final=sum(1 for e in investigation.evidence if e.is_accepted),
        llm_calls=llm_calls,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=input_tokens + output_tokens,
        embedding_calls=r.embedding_calls,
        retrieval_calls=r.retrieval_calls,
        chunks_retrieved=r.chunks_retrieved,
        cache_hits=r.cache_hits,
        cache_misses=r.cache_misses,
        cost=cost,
        execution_fingerprint={
            "engine_version": engine_version,
            "confidence_model_version": confidence_model_version,
            "pricing_table_version": cost.pricing_table_version,
        },
    )
