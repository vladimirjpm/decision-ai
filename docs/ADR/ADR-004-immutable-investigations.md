# ADR-004: Investigations are Immutable After Completion

**Date:** 2026-06-27
**Status:** Accepted

---

## Context

Users will want to challenge, extend or re-run investigations after they are completed.

The question is whether challenges modify the existing Investigation in place, or create a new structure while preserving the original.

## Options Considered

| Option | Pros | Cons |
|--------|------|------|
| **Mutable investigations** | Simple update model; single record per question | No history; previous conclusions lost; audit trail broken |
| **Versioned investigations** | History preserved via versions; single object identity | Complex versioning logic; old versions may become stale silently |
| **Immutable + branching** | Full history; original always reproducible; branches are explicit | Multiple records per question; requires branch management |

## Decision

Completed investigations are **never modified directly**.

User challenges create **Investigation Branches** instead (see ADR-005).

The original Investigation remains unchanged.

## Rationale

Immutability guarantees:

- **Reproducibility** — the original investigation can always be replayed;
- **Auditability** — every conclusion is permanently linked to the evidence that produced it;
- **Complete history** — no previous reasoning is ever silently overwritten.

This is essential for a platform whose primary value is trustworthy, verifiable decision intelligence.

## Consequences

**Positive:**
- Any past conclusion can be independently verified at any point in the future.
- Full audit trail without additional audit logging infrastructure.
- Branching becomes the natural mechanism for exploration.

**Negative / trade-offs:**
- Storage grows with each branch; archiving strategy may be needed.
- Users must understand that "changing" an investigation means creating a branch.

**Related decisions:**
- [ADR-005](ADR-005-investigation-branching.md) — branching is the primary mechanism for evolving investigations.
- [ADR-010](ADR-010-investigation-execution-record.md) — the Execution Record of a run is write-once and immutable, consistent with this guarantee.
