"""Translation between InvestigationTelemetry and its ORM model (ADR-010).

Only non-reproducible facts are persisted. Evidence counts and the confidence
model version are re-derived from the Investigation aggregate on read (ADR-002),
so the stored row stays a pure record of the run.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.application.telemetry import CostEstimate, InvestigationTelemetry
from app.domain.investigation import Investigation

from .models import InvestigationTelemetryModel


def telemetry_to_model(t: InvestigationTelemetry) -> InvestigationTelemetryModel:
    return InvestigationTelemetryModel(
        investigation_id=t.investigation_id,
        duration_ms=t.duration_ms,
        engine_version=t.engine_version,
        llm_calls=t.llm_calls,
        input_tokens=t.input_tokens,
        output_tokens=t.output_tokens,
        embedding_calls=t.embedding_calls,
        retrieval_calls=t.retrieval_calls,
        chunks_retrieved=t.chunks_retrieved,
        cache_hits=t.cache_hits,
        cache_misses=t.cache_misses,
        cost_amount=t.cost.amount,
        cost_currency=t.cost.currency,
        pricing_table_version=t.cost.pricing_table_version,
        execution_fingerprint=dict(t.execution_fingerprint),
        recorded_at=datetime.now(timezone.utc),
    )


def model_to_telemetry(
    model: InvestigationTelemetryModel, investigation: Investigation
) -> InvestigationTelemetry:
    confidence_model_version = (
        investigation.conclusion.confidence_model_version
        if investigation.conclusion is not None
        else ""
    )
    return InvestigationTelemetry(
        investigation_id=model.investigation_id,
        duration_ms=model.duration_ms,
        engine_version=model.engine_version,
        confidence_model_version=confidence_model_version,
        evidence_candidates=len(investigation.evidence),
        evidence_final=sum(1 for e in investigation.evidence if e.is_accepted),
        llm_calls=model.llm_calls,
        input_tokens=model.input_tokens,
        output_tokens=model.output_tokens,
        total_tokens=model.input_tokens + model.output_tokens,
        embedding_calls=model.embedding_calls,
        retrieval_calls=model.retrieval_calls,
        chunks_retrieved=model.chunks_retrieved,
        cache_hits=model.cache_hits,
        cache_misses=model.cache_misses,
        cost=CostEstimate(
            amount=model.cost_amount,
            currency=model.cost_currency,
            pricing_table_version=model.pricing_table_version,
            is_estimated=True,
        ),
        execution_fingerprint=dict(model.execution_fingerprint or {}),
    )
