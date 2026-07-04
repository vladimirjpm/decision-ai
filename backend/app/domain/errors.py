"""Domain-level errors. Pure: no framework or infrastructure imports."""


class DomainError(Exception):
    """Base class for all domain rule violations."""


class InvestigationAlreadyCompleted(DomainError):
    """A completed Investigation is immutable (ADR-004)."""


class InvestigationNotCompleted(DomainError):
    """Branching is only valid from a completed Investigation (ADR-005)."""


class ReasoningNotRecorded(DomainError):
    """An Investigation cannot be completed before reasoning is recorded."""


class ConclusionWithoutEvidence(DomainError):
    """A conclusion must trace to at least one piece of evidence (ADR-001)."""


class UnsupportedEvidenceError(DomainError):
    """A supporting evidence id is missing or not accepted."""


class EvidenceNotFound(DomainError):
    """Referenced evidence does not exist in the Investigation."""


class EvidenceNotRejected(DomainError):
    """The challenge targets evidence that was not actually rejected."""


class EvidenceAlreadyExcluded(DomainError):
    """An exclude-challenge targets evidence that is already set aside."""
