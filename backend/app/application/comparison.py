"""Side-by-side comparison of a branch against its parent (the wow-moment).

This is a read-model / projection: it derives everything from the two
Investigation aggregates and stores nothing of its own.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.domain.investigation import EvidenceVerdict, Investigation

from .errors import CannotCompareRootInvestigation, InvestigationNotFound
from .ports import InvestigationRepository, TelemetryStore
from .telemetry import InvestigationTelemetry


@dataclass(frozen=True)
class VerdictChange:
    source_id: str
    title: str
    old_verdict: str
    new_verdict: str


@dataclass(frozen=True)
class Comparison:
    original_id: str
    branch_id: str
    challenge_description: Optional[str]

    original_conclusion: str
    branch_conclusion: str

    confidence_before: float
    confidence_after: float
    confidence_delta: float

    newly_supporting: tuple[str, ...]  # evidence ids supporting the branch but not the original
    verdict_changes: tuple[VerdictChange, ...]

    # Operational footprint (ADR-010 #10) — a separate register from the
    # epistemic diff above. None when telemetry wasn't recorded for a side.
    duration_before_ms: Optional[int] = None
    duration_after_ms: Optional[int] = None
    cost_before: Optional[float] = None
    cost_after: Optional[float] = None
    cost_delta: Optional[float] = None
    cost_currency: Optional[str] = None
    pricing_table_version: Optional[str] = None


def build_comparison(
    original: Investigation,
    branch: Investigation,
    original_telemetry: Optional[InvestigationTelemetry] = None,
    branch_telemetry: Optional[InvestigationTelemetry] = None,
) -> Comparison:
    orig_concl = original.conclusion
    branch_concl = branch.conclusion
    assert orig_concl is not None and branch_concl is not None  # both completed

    before = orig_concl.confidence.value
    after = branch_concl.confidence.value

    orig_support = set(orig_concl.supporting_evidence_ids)
    newly_supporting = tuple(
        sid for sid in branch_concl.supporting_evidence_ids if sid not in orig_support
    )

    changes: list[VerdictChange] = []
    branch_ids = {e.source_id for e in branch.evidence}
    for orig_ev in original.evidence:
        new_ev = branch.evidence_by_id(orig_ev.source_id)
        if new_ev is not None and new_ev.verdict != orig_ev.verdict:
            changes.append(
                VerdictChange(
                    source_id=orig_ev.source_id,
                    title=orig_ev.title,
                    old_verdict=orig_ev.verdict.value,
                    new_verdict=new_ev.verdict.value,
                )
            )

    cost_before = original_telemetry.cost.amount if original_telemetry else None
    cost_after = branch_telemetry.cost.amount if branch_telemetry else None
    cost_delta = (
        round(cost_after - cost_before, 6)
        if cost_before is not None and cost_after is not None
        else None
    )
    cost_meta = branch_telemetry or original_telemetry

    return Comparison(
        original_id=original.id,
        branch_id=branch.id,
        challenge_description=branch.challenge_description,
        original_conclusion=orig_concl.text,
        branch_conclusion=branch_concl.text,
        confidence_before=before,
        confidence_after=after,
        confidence_delta=round(after - before, 4),
        newly_supporting=newly_supporting,
        verdict_changes=tuple(changes),
        duration_before_ms=original_telemetry.duration_ms if original_telemetry else None,
        duration_after_ms=branch_telemetry.duration_ms if branch_telemetry else None,
        cost_before=cost_before,
        cost_after=cost_after,
        cost_delta=cost_delta,
        cost_currency=cost_meta.cost.currency if cost_meta else None,
        pricing_table_version=cost_meta.cost.pricing_table_version if cost_meta else None,
    )


class CompareInvestigations:
    def __init__(
        self,
        repo: InvestigationRepository,
        telemetry_store: Optional[TelemetryStore] = None,
    ) -> None:
        self._repo = repo
        self._telemetry_store = telemetry_store

    def execute(self, branch_id: str) -> Comparison:
        branch = self._repo.get(branch_id)
        if branch.parent_id is None:
            raise CannotCompareRootInvestigation(branch_id)
        original = self._repo.get(branch.parent_id)
        branch_t = self._telemetry_store.get(branch) if self._telemetry_store else None
        original_t = (
            self._telemetry_store.get(original) if self._telemetry_store else None
        )
        return build_comparison(original, branch, original_t, branch_t)
