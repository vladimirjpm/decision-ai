# ADR-001: Investigation is the Aggregate Root

**Date:** 2026-06-27
**Status:** Accepted

---

## Context

The platform needs a single authoritative domain object that owns the complete decision process — question, hypotheses, evidence, conclusions and branches.

Without a clear aggregate root, the domain model risks becoming fragmented: evidence scattered across repositories, conclusions without traceable origins, and no single source of truth for the investigation lifecycle.

## Decision

**Investigation** is the primary aggregate root of the platform.

All writes to hypotheses, evidence relationships, conclusions and investigation branches pass through the Investigation aggregate.

## Rationale

Every user request creates an Investigation that owns the complete decision process. This provides:

- a single source of truth for the entire investigation lifecycle;
- a clear consistency boundary for domain operations;
- natural ownership of all traceability relationships.

## Consequences

**Positive:**
- All investigation data is reachable from a single root.
- Consistency rules (e.g., conclusion must have evidence) are enforced at the aggregate boundary.
- Investigation lifecycle is managed in one place.

**Negative / trade-offs:**
- Large investigations may accumulate significant state within one aggregate.
- Loading the full Investigation for read-only views may be inefficient; derived views should be generated separately (see ADR-002).

**Related decisions:**
- [ADR-002](ADR-002-decision-graph-generated-view.md) — views are generated from Investigation, not stored as primary entities.
- [ADR-004](ADR-004-immutable-investigations.md) — completed Investigations are immutable.
