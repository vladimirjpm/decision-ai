"""Scripted ReasoningEngine — the Phase 1 implementation behind the port.

It returns canned-but-coherent results so the demo never breaks on stage,
while still flowing through the real aggregate, the confidence model, and the
use-cases. Swapping in a real LLM means implementing ReasoningEngine.reason
elsewhere; nothing else changes (the 'hybrid' approach).

Every challenge a user can see in the UI maps to a scenario here, so every
"Challenge" produces a meaningful Decision Diff (no dead no-op branches):

- include E3  → soft non-financial source dilutes the precise finding   (↓)
- include E5  → speculative op-ed enters as a disputed signal            (↓ less)
- exclude E4  → a strong supporter removed; finding rests on one issuer  (↓ more)
- exclude E2  → the lone counter-signal removed; finding firms up        (↑)

Confidence numbers below are illustrative; the real score is recomputed by the
domain confidence model in the application layer.
"""

from __future__ import annotations

from typing import Optional

from app.application.ports import ReasoningResult
from app.domain.investigation import (
    Conclusion,
    Confidence,
    EvidenceRef,
    EvidenceVerdict,
    Hypothesis,
    InvestigationQuestion,
)

from .catalog import SOURCES

_HYPOTHESES = (
    Hypothesis("H1", "AI regulation risk became materially more prominent after 2022."),
    Hypothesis(
        "H2",
        "Reported AI risk concentrates in formal financial filings, not voluntary reports.",
    ),
)

# Justifications for each relevance score. With the scripted engine these are
# authored; a real LLM would generate them from the source text. Shown in the
# UI when the user clicks a relevance badge ("why X%?").
_RATIONALE = {
    "E1": (
        "Primary 10-K filing (highest source tier) + a dedicated, named "
        "'AI regulation' risk factor directly on-topic. Capped below 1.0 "
        "because it's a single issuer in a single year."
    ),
    "E2": (
        "Primary 10-K filing, but AI appears only once in passing with no "
        "dedicated risk factor — on-topic source, weak signal. Mid score."
    ),
    "E3": (
        "On-topic wording, but a voluntary sustainability report, not a "
        "financial filing — lower source reliability. Low score."
    ),
    "E4": (
        "Primary 10-K filing with a concrete, material AI-linked legal risk. "
        "Slightly below E1 because it's litigation-specific, not regulation."
    ),
    "E5": (
        "Speculative secondary news op-ed, not a primary filing — lowest "
        "source tier. Lowest score."
    ),
}


# Epistemic role (ADR-023 Phase 1): E1 is the 2023 (later) state, E2 the 2022
# (baseline) state of the same trend; together they form one comparison group.
# E4 stands on its own (litigation risk, not part of the 2022-vs-2023 trend).
# E3/E5 are soft/speculative context; E5 becomes counter_evidence only when a
# user includes it and the engine treats it as a disputed (contradicts) signal.
_COMPARISON_GROUP = "ai-regulation-2022-vs-2023"
_ROLE = {
    "E1": ("direct_support", "", ""),
    "E2": ("comparison_baseline", _COMPARISON_GROUP, "increased"),
    "E3": ("context", "", ""),
    "E4": ("direct_support", "", ""),
    "E5": ("context", "", ""),
}


def _ref(
    source_id: str,
    verdict: EvidenceVerdict,
    reason: str,
    relevance: float,
    rationale: str = "",
    role: Optional[tuple[str, str, str]] = None,
) -> EvidenceRef:
    src = SOURCES[source_id]
    role_, group, direction = role if role is not None else _ROLE.get(source_id, ("", "", ""))
    return EvidenceRef(
        source_id=src.id,
        title=src.title,
        excerpt=src.excerpt,
        verdict=verdict,
        reason=reason,
        relevance=relevance,
        relevance_rationale=rationale or _RATIONALE.get(source_id, ""),
        role=role_,
        comparison_group=group,
        comparison_direction=direction,
    )


def _base_evidence() -> dict[str, EvidenceRef]:
    """The evidence verdicts before any challenge."""
    return {
        "E1": _ref(
            "E1",
            EvidenceVerdict.ACCEPTED,
            "2023 10-K adds a dedicated AI regulation risk factor — strong primary signal.",
            0.90,
        ),
        "E2": _ref(
            "E2",
            EvidenceVerdict.CONTRADICTS,
            "2022 10-K mentions AI only once — weak / counter signal.",
            0.50,
        ),
        "E3": _ref(
            "E3",
            EvidenceVerdict.REJECTED,
            "Voluntary sustainability report; non-financial, low reliability — set aside.",
            0.30,
        ),
        "E4": _ref(
            "E4",
            EvidenceVerdict.ACCEPTED,
            "2023 10-K discloses active AI-related litigation risk — strong primary signal.",
            0.85,
        ),
        "E5": _ref(
            "E5",
            EvidenceVerdict.REJECTED,
            "Secondary news op-ed, not a primary filing — set aside.",
            0.20,
        ),
    }


def _ordered(evidence: dict[str, EvidenceRef]) -> tuple[EvidenceRef, ...]:
    return tuple(evidence[k] for k in ("E1", "E2", "E3", "E4", "E5"))


def _result(
    evidence: dict[str, EvidenceRef],
    conclusion_text: str,
    supporting: tuple[str, ...],
    illustrative_confidence: float,
) -> ReasoningResult:
    conclusion = Conclusion(
        text=conclusion_text,
        supporting_evidence_ids=supporting,
        confidence=Confidence(illustrative_confidence),  # recomputed by domain
    )
    return ReasoningResult(_HYPOTHESES, _ordered(evidence), conclusion)


def _base_result() -> ReasoningResult:
    return _result(
        _base_evidence(),
        "AI regulation risk rose sharply after 2022, concentrated in formal "
        "10-K risk factors.",
        ("E1", "E4"),
        0.80,
    )


def _include_e3() -> ReasoningResult:
    ev = _base_evidence()
    ev["E3"] = _ref(
        "E3",
        EvidenceVerdict.ACCEPTED,
        "Included at user request; treated as a soft, non-financial signal.",
        0.55,
    )
    return _result(
        ev,
        "Once non-financial disclosures are included, AI risk signals appear "
        "more broadly but less consistently; the post-2022 trend looks "
        "suggestive rather than conclusive.",
        ("E1", "E4", "E3"),
        0.60,
    )


def _include_e5() -> ReasoningResult:
    ev = _base_evidence()
    ev["E5"] = _ref(
        "E5",
        EvidenceVerdict.CONTRADICTS,
        "Included at user request; speculative secondary source — treated as a disputed signal.",
        0.40,
        role=("counter_evidence", "", ""),
    )
    return _result(
        ev,
        "Including the speculative op-ed adds a disputed signal; the post-2022 "
        "trend still holds, with modestly lower certainty.",
        ("E1", "E4"),
        0.69,
    )


def _exclude_e4() -> ReasoningResult:
    ev = _base_evidence()
    ev["E4"] = _ref(
        "E4",
        EvidenceVerdict.REJECTED,
        "Excluded at user request.",
        0.85,
    )
    return _result(
        ev,
        "With the Globex filing removed, the finding rests on a single issuer "
        "(Acme) — a noticeably weaker basis.",
        ("E1",),
        0.56,
    )


def _exclude_e2() -> ReasoningResult:
    ev = _base_evidence()
    ev["E2"] = _ref(
        "E2",
        EvidenceVerdict.REJECTED,
        "Excluded at user request (the lone counter-signal).",
        0.50,
    )
    return _result(
        ev,
        "With the counter-signal removed, the post-2022 increase reads as "
        "unambiguous across the primary filings.",
        ("E1", "E4"),
        0.94,
    )


class ScriptedReasoningEngine:
    """Implements application.ports.ReasoningEngine with fixed scenarios.

    Only the scenarios below are challengeable; the UI must not expose a
    Challenge action that has no scenario here (it would yield an empty diff).
    """

    # Recorded in the ExecutionRecord (ADR-010). The scripted engine is
    # deterministic and makes no model calls, so its results carry an empty
    # UsageReport (zero tokens, zero cost).
    version = "scripted-v1"

    def reason(
        self,
        question: InvestigationQuestion,
        retrieved_chunks: tuple = (),
        forced_include: frozenset[str] = frozenset(),
        forced_exclude: frozenset[str] = frozenset(),
        allow_followup: bool = False,
        executed_followups: tuple[str, ...] = (),
    ) -> ReasoningResult:
        # Scripted engine ignores retrieved_chunks — it never leaves the
        # hardcoded catalog. Real retrieval only matters once LlmReasoningEngine
        # is wired in (ADR-017). It never requests follow-up retrieval either
        # (ADR-021): allow_followup / executed_followups are accepted and ignored.
        if "E3" in forced_include:
            return _include_e3()
        if "E5" in forced_include:
            return _include_e5()
        if "E4" in forced_exclude:
            return _exclude_e4()
        if "E2" in forced_exclude:
            return _exclude_e2()
        return _base_result()
