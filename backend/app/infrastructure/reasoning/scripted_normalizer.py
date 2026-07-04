"""Scripted DecisionNormalizer — Phase 4.5 implementation (ADR-014).

Returns a fixed DecisionSpec for the demo domain (AI regulation risk in
corporate filings). Mirrors ScriptedReasoningEngine: deterministic, no LLM,
swappable via the DecisionNormalizer port without touching domain or use-cases.
"""

from __future__ import annotations

from app.domain.decision_spec import (
    Alternative,
    Constraint,
    DecisionSpec,
    DecisionType,
    DIMENSIONS_BY_TYPE,
)


class ScriptedDecisionNormalizer:
    """Implements application.ports.DecisionNormalizer with a fixed demo spec."""

    version = "scripted-normalizer-v1"

    def normalize(self, question: str) -> DecisionSpec:  # noqa: ARG002
        decision_type = DecisionType.RISK_ANALYSIS
        return DecisionSpec(
            decision=(
                "How has AI regulation risk evolved in corporate annual reports?"
            ),
            decision_type=decision_type,
            business_goal=(
                "Understand material AI regulation risk exposure as disclosed "
                "in primary financial filings (10-K) across multiple issuers "
                "and years."
            ),
            time_horizon="2021–2023",
            constraints=(
                Constraint(
                    kind="source",
                    text="Prefer primary financial filings (10-K) over voluntary reports",
                    provenance="template",
                ),
            ),
            alternatives=(
                Alternative(
                    "a1",
                    "Voluntary ESG / sustainability reports",
                    "template",
                ),
                Alternative(
                    "a2",
                    "News and analyst commentary",
                    "template",
                ),
            ),
            criteria=DIMENSIONS_BY_TYPE[decision_type],
            canonical_key="risk_analysis:ai_regulation_corporate_filings",
            additional_context=question,
        )
