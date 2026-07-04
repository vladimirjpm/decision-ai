"""Retrieval orchestration (ADR-017 step 2). Mirrors use_cases.py's role for
ReasoningEngine: pure orchestration across a port, no rules of its own.

Not yet wired into CreateInvestigation — that lands in ADR-017 step 5, once
LlmReasoningEngine (step 3) can actually consume retrieved_chunks. Until then
this is exercised standalone (see tests/test_retrieval.py).
"""

from __future__ import annotations

from datetime import datetime, timezone

from .ports import IngestedChunk, RetrievalTrace, Retriever


def run_retrieval(
    trace_id: str,
    question: str,
    chunks: tuple[IngestedChunk, ...],
    retriever: Retriever,
    top_k: int = 5,
) -> RetrievalTrace:
    """Score every chunk, slice the top-K as ``selected``, keep the full
    ranking as ``candidates``. Pure — persisting the trace is the caller's
    job via RetrievalTraceStore, same split as telemetry recording."""
    ranked = retriever.retrieve(question, chunks)
    return RetrievalTrace(
        trace_id=trace_id,
        question=question,
        retrieval_strategy_version=retriever.version,
        candidates=ranked,
        selected=ranked[:top_k],
        created_at=datetime.now(timezone.utc),
    )
