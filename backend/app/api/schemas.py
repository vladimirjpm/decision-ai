"""Pydantic request/response models and mapping from domain objects."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel

from app.application.comparison import Comparison
from app.application.ports import DocumentSummary
from app.application.telemetry import InvestigationTelemetry
from app.application.tree import TreeNode
from app.domain.decision_spec import DecisionSpec
from app.domain.investigation import Conclusion, Investigation


# ---- Runtime config (surfaced in the UI so the active mode is visible) ----

class ConfigOut(BaseModel):
    reasoning_engine: str      # "scripted" (offline, $0) | "llm" (live, paid)
    live: bool                 # True only when the paid LLM engine is active
    llm_model: str             # the model used when live (e.g. claude-haiku-4-5-...)
    confidence_model_version: str
    retriever: str             # "embedding" (semantic) | "lexical" (TF-cosine)


# ---- Eval run provenance (surfaced per theme in the UI) ----

class EvalRunSummary(BaseModel):
    case_id: str
    mode: str          # "live" = real paid API calls; "replay" = recomputed, $0
    paid: bool         # True when the recorded runs were live (billed) calls
    run_count: int
    model: str
    recorded_at: str
    retriever: str     # "embedding" | "lexical" — which run this summary reflects


class EvalRunDetail(BaseModel):
    label: str                 # "base", "p1", ...
    question: str
    verdict: str
    conf_v2: float             # recomputed from stored evidence ($0, deterministic)
    conf_v3: float
    in_play: int               # non-rejected evidence items
    distinct_docs: list[str]   # documents backing the in-play evidence


class EvalCaseReport(BaseModel):
    """Full reproducibility breakdown for one recorded case. Confidence is
    recomputed under both v2 and v3 from the saved evidence — no LLM calls."""
    case_id: str
    mode: str
    paid: bool
    model: str
    recorded_at: str
    retriever: str     # "embedding" | "lexical" — which run this report reflects
    note: str
    runs: list[EvalRunDetail]
    # Aggregate divergence metrics (the point of ADR-016).
    v2_high_band: int          # runs with confidence >= 0.70
    v3_high_band: int
    v2_spread: float           # max - min confidence
    v3_spread: float
    distinct_verdicts: int     # how many different verdict texts across runs
    doc_set_stable: bool       # same document set in every run
    evidence_core: int         # evidence chunks present in ALL runs
    evidence_churned: int      # chunks present in some runs but not all


# ---- Regression Lab (ADR-019-022 milestone showcase, read-only) ----
# All data below is read from recorded JSON in tests/eval/synthetic/runs/ and
# the baseline file; nothing here recomputes or calls an LLM. Holdout is
# surfaced as an aggregate only (see routes._HOLDOUT_MILESTONE) — its gold
# file is never opened, so no holdout case ever reaches these schemas.

class RegressionSplitStatsOut(BaseModel):
    split: str
    total: int
    passed: int
    failed: int
    version: Optional[int]   # gold_version (dev) / holdout_version (holdout)
    recorded_at: str


class RegressionCaseSummaryOut(BaseModel):
    case_id: str
    category: str
    status: str
    confidence: float
    band: str
    accepted_count: int
    verdict: str


class RegressionLabSummaryOut(BaseModel):
    tag: str
    model: str
    retriever: str
    confidence_model: str
    recorded_at: str
    dev: RegressionSplitStatsOut
    holdout: RegressionSplitStatsOut
    cases: list[RegressionCaseSummaryOut]


class RegressionEvidenceOut(BaseModel):
    source_id: str
    title: str
    excerpt: str
    verdict: str
    reason: str
    relevance: float
    source_authority: str
    document_id: str
    page: Optional[int]


class RegressionCaseDetailOut(BaseModel):
    case_id: str
    category: str
    status: str
    confidence: float
    band: str
    accepted_count: int
    question: str
    verdict: str
    evidence: list[RegressionEvidenceOut]
    # False here means the recorded run has no per-check breakdown on disk
    # (required/forbidden/regex/band/breakdown_requires are computed against
    # gold.json at runner time and are not persisted) — the UI should show
    # "-" rather than fabricate a result.
    checks_available: bool


# ---- Decision Normalization (ADR-014) ----

class NormalizeIn(BaseModel):
    question: str


class ConstraintOut(BaseModel):
    kind: str
    text: str
    provenance: str


class AlternativeOut(BaseModel):
    id: str
    label: str
    provenance: str


class EvaluationCriterionOut(BaseModel):
    id: str
    label: str
    provenance: str


class DecisionSpecOut(BaseModel):
    decision: str
    decision_type: str
    business_goal: str
    time_horizon: str
    constraints: list[ConstraintOut]
    alternatives: list[AlternativeOut]
    criteria: list[EvaluationCriterionOut]
    canonical_key: str
    additional_context: str
    normalizer_version: str

    @classmethod
    def from_domain(cls, spec: DecisionSpec, version: str) -> "DecisionSpecOut":
        return cls(
            decision=spec.decision,
            decision_type=spec.decision_type.value,
            business_goal=spec.business_goal,
            time_horizon=spec.time_horizon,
            constraints=[
                ConstraintOut(kind=c.kind, text=c.text, provenance=c.provenance)
                for c in spec.constraints
            ],
            alternatives=[
                AlternativeOut(id=a.id, label=a.label, provenance=a.provenance)
                for a in spec.alternatives
            ],
            criteria=[
                EvaluationCriterionOut(id=c.id, label=c.label, provenance=c.provenance)
                for c in spec.criteria
            ],
            canonical_key=spec.canonical_key,
            additional_context=spec.additional_context,
            normalizer_version=version,
        )


class CreateInvestigationIn(BaseModel):
    question: str = ""


class ChallengeIn(BaseModel):
    evidence_source_id: str
    # "include_rejected" (put a set-aside source back) or "exclude" (remove a
    # source the AI was using).
    type: str = "include_rejected"


class HypothesisOut(BaseModel):
    id: str
    statement: str


class EvidenceOut(BaseModel):
    source_id: str
    title: str
    excerpt: str
    verdict: str
    reason: str
    relevance: float
    relevance_rationale: str
    is_accepted: bool
    # PDF-backed provenance (ADR-017). Empty/null for scripted evidence and for
    # investigations created before migration 0006.
    document_id: str
    page: Optional[int]
    chunk_id: str
    hypothesis_id: Optional[str]
    # Engine-proposed source-authority label (ADR-022); "" = unknown / pre-v4.
    source_authority: str = ""
    # Epistemic-role taxonomy (ADR-023 Phase 1), engine-labeled, descriptive
    # only — does not affect verdict/selection/confidence. "" = not recorded
    # (pre-ADR-023 row); the UI must show that honestly, never a guess.
    role: str = ""
    comparison_group: str = ""
    comparison_direction: str = ""


class ConfidenceContributionOut(BaseModel):
    label: str
    source_id: Optional[str]
    delta: float
    kind: str
    detail: str = ""


class ConclusionOut(BaseModel):
    text: str
    supporting_evidence_ids: list[str]
    confidence: float
    confidence_model_version: str
    breakdown: list[ConfidenceContributionOut]

    @classmethod
    def from_domain(cls, c: Conclusion) -> "ConclusionOut":
        return cls(
            text=c.text,
            supporting_evidence_ids=list(c.supporting_evidence_ids),
            confidence=c.confidence.value,
            confidence_model_version=c.confidence_model_version,
            breakdown=[
                ConfidenceContributionOut(
                    label=f.label,
                    source_id=f.source_id,
                    delta=f.delta,
                    kind=f.kind,
                    detail=f.detail,
                )
                for f in c.breakdown
            ],
        )


class QuestionOut(BaseModel):
    text: str
    assumptions: list[str]
    constraints: list[str]


class CostOut(BaseModel):
    amount: float
    currency: str
    pricing_table_version: str
    is_estimated: bool


class TelemetryOut(BaseModel):
    """Operational explainability — what it took to produce the decision.

    Only present on the response that produced the run (POST). It is not yet
    persisted (MVP-0), so GET responses omit it; persistence and Decision Diff
    deltas arrive in MVP-1.
    """

    duration_ms: int
    engine_version: str
    confidence_model_version: str
    evidence_candidates: int
    evidence_final: int
    llm_calls: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    embedding_calls: int
    retrieval_calls: int
    chunks_retrieved: int
    cache_hits: int
    cache_misses: int
    cost: CostOut
    execution_fingerprint: dict[str, str]

    @classmethod
    def from_domain(cls, t: InvestigationTelemetry) -> "TelemetryOut":
        return cls(
            duration_ms=t.duration_ms,
            engine_version=t.engine_version,
            confidence_model_version=t.confidence_model_version,
            evidence_candidates=t.evidence_candidates,
            evidence_final=t.evidence_final,
            llm_calls=t.llm_calls,
            input_tokens=t.input_tokens,
            output_tokens=t.output_tokens,
            total_tokens=t.total_tokens,
            embedding_calls=t.embedding_calls,
            retrieval_calls=t.retrieval_calls,
            chunks_retrieved=t.chunks_retrieved,
            cache_hits=t.cache_hits,
            cache_misses=t.cache_misses,
            cost=CostOut(
                amount=t.cost.amount,
                currency=t.cost.currency,
                pricing_table_version=t.cost.pricing_table_version,
                is_estimated=t.cost.is_estimated,
            ),
            execution_fingerprint=t.execution_fingerprint,
        )


class InvestigationOut(BaseModel):
    id: str
    parent_id: Optional[str]
    status: str
    challenge_description: Optional[str]
    created_at: datetime
    question: QuestionOut
    hypotheses: list[HypothesisOut]
    evidence: list[EvidenceOut]
    conclusion: Optional[ConclusionOut]
    telemetry: Optional[TelemetryOut] = None

    @classmethod
    def from_domain(
        cls,
        inv: Investigation,
        telemetry: Optional[InvestigationTelemetry] = None,
    ) -> "InvestigationOut":
        return cls(
            id=inv.id,
            parent_id=inv.parent_id,
            status=inv.status.value,
            challenge_description=inv.challenge_description,
            created_at=inv.created_at,
            telemetry=(
                TelemetryOut.from_domain(telemetry) if telemetry is not None else None
            ),
            question=QuestionOut(
                text=inv.question.text,
                assumptions=list(inv.question.assumptions),
                constraints=list(inv.question.constraints),
            ),
            hypotheses=[
                HypothesisOut(id=h.id, statement=h.statement) for h in inv.hypotheses
            ],
            evidence=[
                EvidenceOut(
                    source_id=e.source_id,
                    title=e.title,
                    excerpt=e.excerpt,
                    verdict=e.verdict.value,
                    reason=e.reason,
                    relevance=e.relevance,
                    relevance_rationale=e.relevance_rationale,
                    is_accepted=e.is_accepted,
                    document_id=e.document_id,
                    page=e.page,
                    chunk_id=e.chunk_id,
                    hypothesis_id=e.hypothesis_id,
                    source_authority=e.source_authority,
                    role=e.role,
                    comparison_group=e.comparison_group,
                    comparison_direction=e.comparison_direction,
                )
                for e in inv.evidence
            ],
            conclusion=(
                ConclusionOut.from_domain(inv.conclusion)
                if inv.conclusion is not None
                else None
            ),
        )


class TreeNodeOut(BaseModel):
    id: str
    parentId: Optional[str]
    conclusionLabel: str
    confidence: Optional[float]
    confidenceDelta: Optional[float]
    challengeDescription: Optional[str]
    createdAt: datetime

    @classmethod
    def from_node(cls, n: TreeNode) -> "TreeNodeOut":
        return cls(
            id=n.id,
            parentId=n.parent_id,
            conclusionLabel=n.conclusion_label,
            confidence=n.confidence,
            confidenceDelta=n.confidence_delta,
            challengeDescription=n.challenge_description,
            createdAt=n.created_at,
        )


class VerdictChangeOut(BaseModel):
    source_id: str
    title: str
    old_verdict: str
    new_verdict: str


class ComparisonOut(BaseModel):
    original_id: str
    branch_id: str
    challenge_description: Optional[str]
    original_conclusion: str
    branch_conclusion: str
    confidence_before: float
    confidence_after: float
    confidence_delta: float
    newly_supporting: list[str]
    verdict_changes: list[VerdictChangeOut]
    # Operational footprint deltas (ADR-010 #10); null until telemetry exists.
    duration_before_ms: Optional[int] = None
    duration_after_ms: Optional[int] = None
    cost_before: Optional[float] = None
    cost_after: Optional[float] = None
    cost_delta: Optional[float] = None
    cost_currency: Optional[str] = None
    pricing_table_version: Optional[str] = None

    @classmethod
    def from_domain(cls, c: Comparison) -> "ComparisonOut":
        return cls(
            original_id=c.original_id,
            branch_id=c.branch_id,
            challenge_description=c.challenge_description,
            original_conclusion=c.original_conclusion,
            branch_conclusion=c.branch_conclusion,
            confidence_before=c.confidence_before,
            confidence_after=c.confidence_after,
            confidence_delta=c.confidence_delta,
            newly_supporting=list(c.newly_supporting),
            verdict_changes=[
                VerdictChangeOut(
                    source_id=v.source_id,
                    title=v.title,
                    old_verdict=v.old_verdict,
                    new_verdict=v.new_verdict,
                )
                for v in c.verdict_changes
            ],
            duration_before_ms=c.duration_before_ms,
            duration_after_ms=c.duration_after_ms,
            cost_before=c.cost_before,
            cost_after=c.cost_after,
            cost_delta=c.cost_delta,
            cost_currency=c.cost_currency,
            pricing_table_version=c.pricing_table_version,
        )


# ---- Document ingestion (ADR-017 step 1) ----


class DocumentOut(BaseModel):
    document_id: str
    title: str
    chunk_count: int

    @classmethod
    def from_domain(cls, d: DocumentSummary) -> "DocumentOut":
        return cls(document_id=d.document_id, title=d.title, chunk_count=d.chunk_count)
