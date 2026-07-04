"""The Investigation aggregate and its value objects.

This module is the heart of the platform and is intentionally free of any
framework, ORM, or LLM dependency. Everything here is plain Python so the
domain rules (ADR-001 aggregate root, ADR-004 immutability, ADR-005 branching)
can be reasoned about and tested in isolation. PostgreSQL is the primary
persistence adapter, but it lives entirely in the infrastructure layer and
never leaks into this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Iterable, Optional
from uuid import uuid4

from .errors import (
    ConclusionWithoutEvidence,
    EvidenceAlreadyExcluded,
    EvidenceNotFound,
    EvidenceNotRejected,
    InvestigationAlreadyCompleted,
    InvestigationNotCompleted,
    ReasoningNotRecorded,
    UnsupportedEvidenceError,
)


def _new_id() -> str:
    return uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


class EvidenceVerdict(str, Enum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CONTRADICTS = "contradicts"


class InvestigationStatus(str, Enum):
    DRAFT = "draft"
    COMPLETED = "completed"


@dataclass(frozen=True)
class Confidence:
    """A 0..1 confidence score."""

    value: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.value <= 1.0:
            raise ValueError(f"confidence must be in [0,1], got {self.value}")


@dataclass(frozen=True)
class InvestigationQuestion:
    text: str
    assumptions: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()

    def with_assumption(self, assumption: str) -> "InvestigationQuestion":
        return InvestigationQuestion(
            text=self.text,
            assumptions=self.assumptions + (assumption,),
            constraints=self.constraints,
        )


@dataclass(frozen=True)
class Hypothesis:
    id: str
    statement: str


@dataclass(frozen=True)
class EvidenceRef:
    """Evidence belongs to an Investigation but references an external source.

    Title/excerpt are a denormalised snapshot of the source at evaluation time,
    which keeps a completed Investigation reproducible even if the source later
    changes (ADR-003, ADR-004).
    """

    source_id: str
    title: str
    excerpt: str
    verdict: EvidenceVerdict
    reason: str
    relevance: float
    # Human-readable justification for the relevance score (explainability,
    # ADR-006). Empty until the reasoning engine fills it.
    relevance_rationale: str = ""
    # PDF-backed provenance (ADR-017). Empty for scripted/non-document evidence.
    document_id: str = ""
    page: Optional[int] = None
    chunk_id: str = ""
    # Which hypothesis this evidence supports or contradicts (ADR-017 contract).
    hypothesis_id: Optional[str] = None
    # Source-authority label proposed by the reasoning engine (ADR-022): one of
    # official_policy / specification / internal_memo / press_release /
    # news_report / forum_post. Empty = unknown (pre-v4 evidence, scripted
    # engine) — confidence v4 weighs it neutrally (1.0).
    source_authority: str = ""
    # Epistemic-role taxonomy (ADR-023 Phase 1), engine-labeled, descriptive
    # only: role in direct_support / comparison_baseline / counter_evidence /
    # context; comparison_group links members of one comparison; direction is
    # what the completed comparison shows. Empty = not recorded (pre-ADR-023
    # rows). None of these three fields affect verdict, selection, or
    # confidence — the confidence model (v2/v3/v4) never reads them.
    role: str = ""
    comparison_group: str = ""
    comparison_direction: str = ""

    @property
    def is_accepted(self) -> bool:
        return self.verdict == EvidenceVerdict.ACCEPTED


@dataclass(frozen=True)
class ConfidenceContribution:
    """One line of the confidence breakdown (explainability for "why X%?")."""

    label: str
    source_id: Optional[str]
    delta: float
    kind: str  # base | support | contradict | weak
    # Human-readable derivation, shown under "Show calculation details" (e.g.
    # "50% relevance x 0.28 support weight"). Empty for older v1 records.
    detail: str = ""


@dataclass(frozen=True)
class Conclusion:
    text: str
    supporting_evidence_ids: tuple[str, ...]
    confidence: Confidence
    breakdown: tuple[ConfidenceContribution, ...] = ()
    confidence_model_version: str = ""


# --- Challenges (ADR-005) -------------------------------------------------
# Each challenge type describes a divergence: it validates itself against the
# parent's evidence, produces an assumption for the branch, and tells the
# ReasoningEngine what to force (include / exclude). New challenge types
# (ChangeAssumption, AlternativeHypothesis) plug in the same way — branch()
# stays generic (Open/Closed).


@dataclass(frozen=True)
class IncludeRejectedEvidence:
    """Put a previously set-aside (rejected) source back into play."""

    evidence_source_id: str

    @property
    def description(self) -> str:
        return (
            f"Include previously set-aside evidence "
            f"'{self.evidence_source_id}' and re-run"
        )

    def as_assumption(self) -> str:
        return f"Force-include evidence {self.evidence_source_id} (was set aside)"

    def directives(self) -> tuple[frozenset[str], frozenset[str]]:
        return frozenset({self.evidence_source_id}), frozenset()

    def validate(self, evidence: dict[str, "EvidenceRef"]) -> None:
        ev = evidence.get(self.evidence_source_id)
        if ev is None:
            raise EvidenceNotFound(self.evidence_source_id)
        if ev.verdict is not EvidenceVerdict.REJECTED:
            raise EvidenceNotRejected(
                f"{self.evidence_source_id} is {ev.verdict.value}, not set aside"
            )


@dataclass(frozen=True)
class ExcludeEvidence:
    """Remove a source the AI was using (accepted or contradicting) and re-run."""

    evidence_source_id: str

    @property
    def description(self) -> str:
        return (
            f"Exclude evidence '{self.evidence_source_id}' "
            f"the AI was using and re-run"
        )

    def as_assumption(self) -> str:
        return f"Force-exclude evidence {self.evidence_source_id} (was in play)"

    def directives(self) -> tuple[frozenset[str], frozenset[str]]:
        return frozenset(), frozenset({self.evidence_source_id})

    def validate(self, evidence: dict[str, "EvidenceRef"]) -> None:
        ev = evidence.get(self.evidence_source_id)
        if ev is None:
            raise EvidenceNotFound(self.evidence_source_id)
        if ev.verdict is EvidenceVerdict.REJECTED:
            raise EvidenceAlreadyExcluded(
                f"{self.evidence_source_id} is already set aside"
            )


# Union of the challenge family.
Challenge = IncludeRejectedEvidence | ExcludeEvidence


class Investigation:
    """Aggregate root. All writes to hypotheses, evidence and conclusion pass
    through here (ADR-001)."""

    def __init__(
        self,
        *,
        id: str,
        question: InvestigationQuestion,
        status: InvestigationStatus,
        hypotheses: Iterable[Hypothesis],
        evidence: Iterable[EvidenceRef],
        conclusion: Optional[Conclusion],
        parent_id: Optional[str],
        challenge_description: Optional[str],
        created_at: datetime,
    ) -> None:
        self._id = id
        self._question = question
        self._status = status
        self._hypotheses: list[Hypothesis] = list(hypotheses)
        self._evidence: dict[str, EvidenceRef] = {e.source_id: e for e in evidence}
        self._conclusion = conclusion
        self._parent_id = parent_id
        self._challenge_description = challenge_description
        self._created_at = created_at

    # --- factories --------------------------------------------------------

    @classmethod
    def start(cls, question: InvestigationQuestion) -> "Investigation":
        return cls(
            id=_new_id(),
            question=question,
            status=InvestigationStatus.DRAFT,
            hypotheses=[],
            evidence=[],
            conclusion=None,
            parent_id=None,
            challenge_description=None,
            created_at=_now(),
        )

    @classmethod
    def rehydrate(
        cls,
        *,
        id: str,
        question: InvestigationQuestion,
        status: InvestigationStatus,
        hypotheses: Iterable[Hypothesis],
        evidence: Iterable[EvidenceRef],
        conclusion: Optional[Conclusion],
        parent_id: Optional[str],
        challenge_description: Optional[str],
        created_at: datetime,
    ) -> "Investigation":
        """Reconstruct from persistence without re-running domain transitions."""
        return cls(
            id=id,
            question=question,
            status=status,
            hypotheses=hypotheses,
            evidence=evidence,
            conclusion=conclusion,
            parent_id=parent_id,
            challenge_description=challenge_description,
            created_at=created_at,
        )

    # --- behaviour --------------------------------------------------------

    def record_reasoning(
        self,
        hypotheses: Iterable[Hypothesis],
        evidence: Iterable[EvidenceRef],
        conclusion: Conclusion,
    ) -> None:
        if self._status is InvestigationStatus.COMPLETED:
            raise InvestigationAlreadyCompleted(self._id)
        self._hypotheses = list(hypotheses)
        self._evidence = {e.source_id: e for e in evidence}
        self._conclusion = conclusion

    def complete(self) -> None:
        if self._status is InvestigationStatus.COMPLETED:
            raise InvestigationAlreadyCompleted(self._id)
        if self._conclusion is None:
            raise ReasoningNotRecorded(self._id)
        if not self._conclusion.supporting_evidence_ids:
            raise ConclusionWithoutEvidence(self._id)
        for sid in self._conclusion.supporting_evidence_ids:
            ev = self._evidence.get(sid)
            if ev is None:
                raise UnsupportedEvidenceError(f"unknown supporting evidence {sid}")
            if not ev.is_accepted:
                raise UnsupportedEvidenceError(
                    f"supporting evidence {sid} is not accepted ({ev.verdict.value})"
                )
        self._status = InvestigationStatus.COMPLETED

    def branch(self, challenge: Challenge) -> "Investigation":
        """Create a new Investigation that diverges at the challenge point.

        The original is never modified (ADR-004). The branch starts empty and
        is filled by the application via record_reasoning + complete.
        """
        if self._status is not InvestigationStatus.COMPLETED:
            raise InvestigationNotCompleted(self._id)
        challenge.validate(self._evidence)
        return Investigation(
            id=_new_id(),
            question=self._question.with_assumption(challenge.as_assumption()),
            status=InvestigationStatus.DRAFT,
            hypotheses=[],
            evidence=[],
            conclusion=None,
            parent_id=self._id,
            challenge_description=challenge.description,
            created_at=_now(),
        )

    # --- read-only accessors ---------------------------------------------

    @property
    def id(self) -> str:
        return self._id

    @property
    def question(self) -> InvestigationQuestion:
        return self._question

    @property
    def status(self) -> InvestigationStatus:
        return self._status

    @property
    def hypotheses(self) -> tuple[Hypothesis, ...]:
        return tuple(self._hypotheses)

    @property
    def evidence(self) -> tuple[EvidenceRef, ...]:
        return tuple(self._evidence.values())

    def evidence_by_id(self, source_id: str) -> Optional[EvidenceRef]:
        return self._evidence.get(source_id)

    @property
    def conclusion(self) -> Optional[Conclusion]:
        return self._conclusion

    @property
    def parent_id(self) -> Optional[str]:
        return self._parent_id

    @property
    def challenge_description(self) -> Optional[str]:
        return self._challenge_description

    @property
    def created_at(self) -> datetime:
        return self._created_at
