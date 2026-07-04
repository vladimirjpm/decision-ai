"""Real-LLM ReasoningEngine — Opus 4.8 behind the ReasoningEngine port (ADR-017 step 3).

Consumes retrieved chunks (ADR-017 step 2), asks Claude to judge each one with
structured output, and maps the response into the domain ReasoningResult. The
model never sets the confidence number — it produces verdicts + relevance, and
the domain confidence model (ADR-007) derives the score in the application layer.

Swapping this in is a config change (DECISIONAI_REASONING_ENGINE=llm) with zero
edits to domain or application — it satisfies the same port as ScriptedReasoningEngine.

Requires ANTHROPIC_API_KEY (or an `ant auth login` profile). The client is
injectable so the prompt-building and response-mapping paths are testable
without a network call.
"""

from __future__ import annotations

from typing import Literal, Optional, Protocol

from pydantic import BaseModel, ConfigDict

from app.application.ports import ReasoningResult, RetrievedChunk
from app.application.telemetry import ModelUsage, RetrievalUsage, UsageReport
from app.domain.investigation import (
    Conclusion,
    Confidence,
    EvidenceRef,
    EvidenceVerdict,
    Hypothesis,
    InvestigationQuestion,
)

from .llm_prompt import SYSTEM_PROMPT, build_user_prompt

# Defaults — the wired-in values come from Settings via deps.py (config, not code).
# These stand in only when the engine is constructed directly (e.g. tests).
DEFAULT_MODEL = "claude-opus-4-8"
DEFAULT_EFFORT = "high"
DEFAULT_MAX_TOKENS = 8000
DEFAULT_TIMEOUT_SECONDS = 600.0

# Placeholder confidence: the engine returns a Conclusion, but _finalize discards
# this number and recomputes it from the evidence (ADR-007). We pass the neutral
# prior so the object is valid without implying the engine judged confidence.
_NEUTRAL_PRIOR = 0.50


# --- structured-output schema (what the model must return) ----------------
# extra="forbid" makes Pydantic emit additionalProperties:false, which the
# structured-outputs API requires on every object.


class _EvidenceOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    verdict: Literal["accepted", "contradicts", "rejected"]
    reason: str
    relevance: float
    relevance_rationale: str
    hypothesis_id: str
    excerpt: str
    # ADR-022: what kind of source the chunk text reads as. Defaulted so
    # pre-v4 payloads (and models that omit it) parse as "unknown".
    source_authority: Literal[
        "official_policy", "specification", "internal_memo",
        "press_release", "news_report", "forum_post", "unknown",
    ] = "unknown"
    # ADR-023 Phase 1: epistemic role, orthogonal to verdict/scoring. Defaulted
    # so pre-ADR-023 payloads (and models that omit it) parse as "not recorded".
    role: Literal[
        "direct_support", "comparison_baseline", "counter_evidence", "context", "",
    ] = ""
    comparison_group: str = ""
    comparison_direction: Literal["increased", "decreased", "unchanged", ""] = ""


class _HypothesisOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    statement: str


class _ReasoningOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hypotheses: list[_HypothesisOut]
    evidence: list[_EvidenceOut]
    verdict: str
    supporting_chunk_ids: list[str]
    # ADR-021: search queries the model wants run before it can ground the
    # verdict. Defaulted so pre-ADR-021 payloads (and models that omit the
    # field) parse as "no follow-up needed".
    followup_queries: list[str] = []


class _MessagesClient(Protocol):
    """The slice of anthropic.Anthropic this engine uses (injectable for tests)."""

    @property
    def messages(self) -> object: ...


class LlmReasoningEngine:
    def __init__(
        self,
        client: Optional[_MessagesClient] = None,
        model: str = DEFAULT_MODEL,
        effort: str = DEFAULT_EFFORT,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        api_key: Optional[str] = None,
    ) -> None:
        # Lazy import + construction so importing this module never requires the
        # SDK or a key; only instantiating the real engine does.
        if client is None:
            import anthropic

            # api_key=None -> SDK falls back to its own resolution
            # (ANTHROPIC_API_KEY env var, `ant auth login` profile, ...).
            client = anthropic.Anthropic(timeout=timeout_seconds, api_key=api_key)
        self._client = client
        self._model = model
        self._effort = effort
        self._max_tokens = max_tokens
        # The exact model that produced a run is recorded in the ExecutionRecord
        # (ADR-010) so results stay attributable when the configured model changes.
        self.version = f"llm-{model}-v1"

    def reason(
        self,
        question: InvestigationQuestion,
        retrieved_chunks: tuple[RetrievedChunk, ...] = (),
        forced_include: frozenset[str] = frozenset(),
        forced_exclude: frozenset[str] = frozenset(),
        allow_followup: bool = False,
        executed_followups: tuple[str, ...] = (),
    ) -> ReasoningResult:
        user_prompt = build_user_prompt(
            question, retrieved_chunks, forced_include, forced_exclude,
            allow_followup=allow_followup,
            executed_followups=executed_followups,
        )
        response = self._client.messages.create(
            model=self._model,
            max_tokens=self._max_tokens,
            thinking={"type": "adaptive"},
            output_config={
                "effort": self._effort,
                "format": {
                    "type": "json_schema",
                    "schema": _ReasoningOut.model_json_schema(),
                },
            },
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
        )
        parsed = _ReasoningOut.model_validate_json(_first_text(response))
        chunk_index = {c.chunk_id: c for c in retrieved_chunks}
        return ReasoningResult(
            hypotheses=tuple(
                Hypothesis(id=h.id, statement=h.statement) for h in parsed.hypotheses
            ),
            evidence=tuple(
                _to_evidence_ref(e, chunk_index) for e in parsed.evidence
            ),
            conclusion=Conclusion(
                text=parsed.verdict,
                supporting_evidence_ids=tuple(parsed.supporting_chunk_ids),
                confidence=Confidence(_NEUTRAL_PRIOR),
            ),
            usage=_usage_from_response(
                response, self._model, len(retrieved_chunks)
            ),
            # Honoured by the orchestrator only when it offered the round
            # (ADR-021); blank/whitespace queries are dropped defensively.
            followup_queries=tuple(
                q.strip() for q in parsed.followup_queries if q.strip()
            ),
        )


def _to_evidence_ref(
    out: _EvidenceOut, chunk_index: dict[str, RetrievedChunk]
) -> EvidenceRef:
    """Merge the model's judgement with the chunk's provenance. source_id is the
    chunk_id so the whole chain (retrieval trace → evidence → conclusion) keys off
    one stable id (ADR-017). A chunk the model names but we didn't send has no
    provenance — its page/document stay empty rather than fabricated."""
    chunk = chunk_index.get(out.chunk_id)
    document_id = chunk.document_id if chunk else ""
    page = chunk.page if chunk else None
    title = f"{document_id} (p.{page})" if chunk else out.chunk_id
    return EvidenceRef(
        source_id=out.chunk_id,
        title=title,
        excerpt=out.excerpt,
        verdict=EvidenceVerdict(out.verdict),
        reason=out.reason,
        relevance=out.relevance,
        relevance_rationale=out.relevance_rationale,
        document_id=document_id,
        page=page,
        chunk_id=out.chunk_id,
        hypothesis_id=out.hypothesis_id,
        # "unknown" maps to "" (the domain's neutral value) so it reads the
        # same as pre-v4 evidence everywhere downstream.
        source_authority="" if out.source_authority == "unknown" else out.source_authority,
        role=out.role,
        comparison_group=out.comparison_group,
        comparison_direction=out.comparison_direction,
    )


def _first_text(response: object) -> str:
    """Extract the first text block. With output_config.format the response is a
    single text block of schema-valid JSON."""
    for block in response.content:  # type: ignore[attr-defined]
        if getattr(block, "type", None) == "text":
            return block.text
    raise ValueError("LLM response contained no text block")


def _usage_from_response(
    response: object, model: str, chunks_retrieved: int
) -> UsageReport:
    usage = getattr(response, "usage", None)
    if usage is None:
        return UsageReport(retrieval=RetrievalUsage(chunks_retrieved=chunks_retrieved))
    return UsageReport(
        models=(
            ModelUsage(
                model_name=model,
                input_tokens=getattr(usage, "input_tokens", 0) or 0,
                output_tokens=getattr(usage, "output_tokens", 0) or 0,
                calls=1,
            ),
        ),
        retrieval=RetrievalUsage(chunks_retrieved=chunks_retrieved),
    )
