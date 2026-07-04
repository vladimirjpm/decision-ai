"""ADR-017 step 3: LlmReasoningEngine — prompt building + response mapping.

No network: a fake client returns a canned schema-valid JSON message, so the
prompt-construction and domain-mapping paths are exercised deterministically.
A live smoke test against the real API is gated on ANTHROPIC_API_KEY (skipped
when unset).
"""

import json
import os
from dataclasses import dataclass

import pytest

from app.application.ports import RetrievedChunk
from app.domain.investigation import EvidenceVerdict, InvestigationQuestion
from app.infrastructure.reasoning.llm import LlmReasoningEngine
from app.infrastructure.reasoning.llm_prompt import build_user_prompt

CHUNKS = (
    RetrievedChunk("acme-10k", 1, "acme-10k:p1:c1", "We face material AI regulation risk.", 0.9),
    RetrievedChunk("acme-10k", 2, "acme-10k:p2:c1", "No material legal proceedings.", 0.2),
)

_CANNED = {
    "hypotheses": [{"id": "H1", "statement": "AI regulation risk is material."}],
    "evidence": [
        {
            "chunk_id": "acme-10k:p1:c1",
            "verdict": "accepted",
            "reason": "Directly states material AI regulation risk.",
            "relevance": 0.9,
            "relevance_rationale": "Primary filing, on-topic, explicit.",
            "hypothesis_id": "H1",
            "excerpt": "material AI regulation risk",
        },
        {
            "chunk_id": "acme-10k:p2:c1",
            "verdict": "rejected",
            "reason": "Off-topic — about legal proceedings generally.",
            "relevance": 0.1,
            "relevance_rationale": "No AI mention.",
            "hypothesis_id": "H1",
            "excerpt": "No material legal proceedings",
        },
    ],
    "verdict": "AI regulation risk is material for Acme.",
    "supporting_chunk_ids": ["acme-10k:p1:c1"],
}


# --- fake anthropic client -------------------------------------------------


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
        self.last_call: dict | None = None

    def create(self, **kwargs) -> _Response:
        self.last_call = kwargs
        return _Response(
            content=[_Block("text", json.dumps(self._payload))],
            usage=_Usage(input_tokens=1200, output_tokens=300),
        )


class _FakeClient:
    def __init__(self, payload: dict) -> None:
        self.messages = _FakeMessages(payload)


# --- prompt building (pure) ------------------------------------------------


def test_prompt_includes_every_chunk_and_challenge_directives():
    prompt = build_user_prompt(
        InvestigationQuestion(text="Is AI regulation risk material?"),
        CHUNKS,
        forced_include=frozenset({"acme-10k:p2:c1"}),
        forced_exclude=frozenset(),
    )
    assert "Is AI regulation risk material?" in prompt
    assert "acme-10k:p1:c1" in prompt and "acme-10k:p2:c1" in prompt
    assert "material ai regulation risk" in prompt.lower()
    assert "bring these previously set-aside chunks back" in prompt
    # No follow-up framing unless the orchestrator asks for it (ADR-021).
    assert "FOLLOW-UP RETRIEVAL" not in prompt


def test_system_prompt_keeps_false_premise_polarity_rule():
    # ADR-020 addendum: premise-refuting chunks must be ACCEPTED as support of
    # the premise-rejecting conclusion. Guards against the confirmed drift
    # (fp-002 refused twice) coming back via prompt edits.
    from app.infrastructure.reasoning.llm_prompt import SYSTEM_PROMPT
    assert "FALSE PREMISES" in SYSTEM_PROMPT
    assert "never to the question's premise" in SYSTEM_PROMPT


def test_prompt_renders_followup_offer():
    prompt = build_user_prompt(
        InvestigationQuestion(text="q"), CHUNKS,
        forced_include=frozenset(), forced_exclude=frozenset(),
        allow_followup=True,
    )
    assert "FOLLOW-UP RETRIEVAL AVAILABLE" in prompt
    assert "ABSENCE" in prompt  # the absence rule is the point of the offer


def test_prompt_renders_final_pass_after_followups():
    prompt = build_user_prompt(
        InvestigationQuestion(text="q"), CHUNKS,
        forced_include=frozenset(), forced_exclude=frozenset(),
        executed_followups=("Cobalt Systems certification status",),
    )
    assert "FOLLOW-UP RETRIEVAL ALREADY PERFORMED" in prompt
    assert "Cobalt Systems certification status" in prompt
    assert "FINAL pass" in prompt
    assert "FOLLOW-UP RETRIEVAL AVAILABLE" not in prompt


# --- response mapping ------------------------------------------------------


def test_maps_response_to_domain_evidence_and_conclusion():
    engine = LlmReasoningEngine(client=_FakeClient(_CANNED))

    result = engine.reason(
        InvestigationQuestion(text="Is AI regulation risk material?"),
        retrieved_chunks=CHUNKS,
    )

    assert [h.id for h in result.hypotheses] == ["H1"]
    by_id = {e.source_id: e for e in result.evidence}
    accepted = by_id["acme-10k:p1:c1"]
    assert accepted.verdict is EvidenceVerdict.ACCEPTED
    assert accepted.document_id == "acme-10k" and accepted.page == 1
    assert accepted.chunk_id == "acme-10k:p1:c1"
    assert accepted.hypothesis_id == "H1"
    assert by_id["acme-10k:p2:c1"].verdict is EvidenceVerdict.REJECTED
    assert result.conclusion.text == "AI regulation risk is material for Acme."
    assert result.conclusion.supporting_evidence_ids == ("acme-10k:p1:c1",)


def test_followup_queries_pass_through_and_default_empty():
    # Old payloads (no field) parse as "no follow-up needed"; when present,
    # blank entries are dropped and the rest reach the orchestrator (ADR-021).
    engine = LlmReasoningEngine(client=_FakeClient(_CANNED))
    assert engine.reason(
        InvestigationQuestion(text="q"), retrieved_chunks=CHUNKS
    ).followup_queries == ()

    payload = {**_CANNED, "followup_queries": ["Cobalt cert status", "  ", ""]}
    engine = LlmReasoningEngine(client=_FakeClient(payload))
    assert engine.reason(
        InvestigationQuestion(text="q"), retrieved_chunks=CHUNKS
    ).followup_queries == ("Cobalt cert status",)


def test_engine_does_not_set_final_confidence():
    # The engine returns the neutral prior; _finalize recomputes the real number.
    engine = LlmReasoningEngine(client=_FakeClient(_CANNED))
    result = engine.reason(
        InvestigationQuestion(text="q"), retrieved_chunks=CHUNKS
    )
    assert result.conclusion.confidence.value == 0.50


def test_usage_reports_tokens_and_chunk_count():
    engine = LlmReasoningEngine(client=_FakeClient(_CANNED))
    result = engine.reason(
        InvestigationQuestion(text="q"), retrieved_chunks=CHUNKS
    )
    assert result.usage.models[0].input_tokens == 1200
    assert result.usage.models[0].output_tokens == 300
    assert result.usage.retrieval.chunks_retrieved == 2


def test_call_uses_opus_and_structured_output():
    client = _FakeClient(_CANNED)
    LlmReasoningEngine(client=client).reason(
        InvestigationQuestion(text="q"), retrieved_chunks=CHUNKS
    )
    call = client.messages.last_call
    assert call["model"] == "claude-opus-4-8"
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert call["thinking"] == {"type": "adaptive"}


# --- live smoke test (opt-in) ----------------------------------------------


@pytest.mark.skipif(
    not os.environ.get("ANTHROPIC_API_KEY"),
    reason="ANTHROPIC_API_KEY not set — live LLM call skipped",
)
def test_live_reasoner_returns_a_verdict():
    result = LlmReasoningEngine().reason(
        InvestigationQuestion(text="Is AI regulation risk material for Acme?"),
        retrieved_chunks=CHUNKS,
    )
    assert result.conclusion.text
    assert len(result.evidence) == len(CHUNKS)
