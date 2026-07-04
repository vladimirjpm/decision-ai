"""Decision Normalization domain types (ADR-014).

Pure domain — no framework, no LLM, no infrastructure imports.
A DecisionSpec is the canonical, user-confirmed statement of what is being
decided. It is produced by a DecisionNormalizer and confirmed by the user
before any investigation begins.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Literal


class DecisionType(str, Enum):
    """Closed taxonomy of decision kinds (ADR-014).

    LLM classifies *into* this set — never emits a free string.
    Extend via ADR; do not add values ad-hoc.
    """

    MARKET_ENTRY = "market_entry"
    LEGAL_ENTITY_SETUP = "legal_entity_setup"
    BUILD_VS_BUY = "build_vs_buy"
    VENDOR_SELECTION = "vendor_selection"
    PRICING_CHANGE = "pricing_change"
    HIRING_PLAN = "hiring_plan"
    RISK_ANALYSIS = "risk_analysis"
    OTHER = "other"


# Where a field's value came from.  Shown in the UI so users can see what the
# AI extracted vs. what came from a fixed template vs. what they added.
Provenance = Literal["user_stated", "ai_suggested", "template", "user_added"]


@dataclass(frozen=True)
class Constraint:
    kind: Literal["budget", "timeline", "policy", "source", "other"]
    text: str
    provenance: Provenance


@dataclass(frozen=True)
class Alternative:
    id: str
    label: str
    provenance: Provenance


@dataclass(frozen=True)
class EvaluationCriterion:
    id: str
    label: str
    provenance: Provenance


@dataclass(frozen=True)
class DecisionSpec:
    """Canonical, confirmed statement of what is being decided.

    canonical_key: stable hash used for deduplication and grouping.
    Computed by the normalizer; never derived client-side.
    """

    decision: str
    decision_type: DecisionType
    business_goal: str
    time_horizon: str
    constraints: tuple[Constraint, ...]
    alternatives: tuple[Alternative, ...]
    criteria: tuple[EvaluationCriterion, ...]
    canonical_key: str
    additional_context: str = ""


# Static dimensions-by-type (ADR-014 §5): criteria that always apply to a
# given decision type, derived deterministically without an LLM call.
DIMENSIONS_BY_TYPE: dict[DecisionType, tuple[EvaluationCriterion, ...]] = {
    DecisionType.MARKET_ENTRY: (
        EvaluationCriterion("c1", "Revenue opportunity", "template"),
        EvaluationCriterion("c2", "Market access requirements", "template"),
        EvaluationCriterion("c3", "Operating cost", "template"),
        EvaluationCriterion("c4", "Sales-cycle friction", "template"),
        EvaluationCriterion("c5", "Risks and unknowns", "template"),
    ),
    DecisionType.LEGAL_ENTITY_SETUP: (
        EvaluationCriterion("c1", "Legal and compliance requirements", "template"),
        EvaluationCriterion("c2", "Tax impact", "template"),
        EvaluationCriterion("c3", "Setup cost and timeline", "template"),
        EvaluationCriterion("c4", "Operational complexity", "template"),
    ),
    DecisionType.BUILD_VS_BUY: (
        EvaluationCriterion("c1", "Build cost and timeline", "template"),
        EvaluationCriterion("c2", "Buy / license cost", "template"),
        EvaluationCriterion("c3", "Strategic control", "template"),
        EvaluationCriterion("c4", "Maintenance burden", "template"),
        EvaluationCriterion("c5", "Integration complexity", "template"),
    ),
    DecisionType.VENDOR_SELECTION: (
        EvaluationCriterion("c1", "Total cost of ownership", "template"),
        EvaluationCriterion("c2", "Vendor reliability and support", "template"),
        EvaluationCriterion("c3", "Feature fit", "template"),
        EvaluationCriterion("c4", "Integration and lock-in risk", "template"),
    ),
    DecisionType.PRICING_CHANGE: (
        EvaluationCriterion("c1", "Revenue impact", "template"),
        EvaluationCriterion("c2", "Churn risk", "template"),
        EvaluationCriterion("c3", "Competitive positioning", "template"),
        EvaluationCriterion("c4", "Customer segment sensitivity", "template"),
    ),
    DecisionType.HIRING_PLAN: (
        EvaluationCriterion("c1", "Headcount cost", "template"),
        EvaluationCriterion("c2", "Time-to-hire", "template"),
        EvaluationCriterion("c3", "Labour law and compliance", "template"),
        EvaluationCriterion("c4", "Team capacity impact", "template"),
    ),
    DecisionType.RISK_ANALYSIS: (
        EvaluationCriterion("c1", "Risk materiality", "template"),
        EvaluationCriterion("c2", "Source reliability", "template"),
        EvaluationCriterion("c3", "Trend over time", "template"),
        EvaluationCriterion("c4", "Regulatory or legal exposure", "template"),
        EvaluationCriterion("c5", "Board-level governance signals", "template"),
    ),
    DecisionType.OTHER: (
        EvaluationCriterion("c1", "Primary objective", "template"),
        EvaluationCriterion("c2", "Key constraints", "template"),
        EvaluationCriterion("c3", "Main risks", "template"),
    ),
}
