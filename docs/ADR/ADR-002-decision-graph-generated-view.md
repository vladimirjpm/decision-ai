# ADR-002: Decision Graph is a Generated View

**Date:** 2026-06-27
**Status:** Accepted

---

## Context

A Decision Graph — a visual representation of hypotheses, evidence relationships, and conclusions — is a key user-facing feature of the platform.

The question is whether the graph is a first-class domain entity (stored and maintained independently) or a projection derived from the Investigation aggregate.

## Options Considered

| Option | Pros | Cons |
|--------|------|------|
| **Graph as primary entity** | Fast reads; graph has its own lifecycle | Domain duplication; graph can diverge from Investigation; two sources of truth |
| **Graph as generated view** | Single source of truth; no synchronisation needed; domain stays clean | Generation must be fast enough for interactive use |

## Decision

Decision Graph is **not** a primary domain entity.

It is generated on demand from the Investigation aggregate.

## Rationale

The graph is a visualization of the investigation rather than the investigation itself.

Storing it as a separate entity would create two sources of truth and require synchronisation logic. Generating it from Investigation keeps the domain model independent of any specific presentation layer.

## Consequences

**Positive:**
- No risk of graph diverging from the investigation data.
- Presentation layer can evolve independently (different graph layouts, filters) without touching the domain.
- New view types can be added without domain changes.

**Negative / trade-offs:**
- Graph generation must be efficient enough for interactive use; caching may be needed.
- Complex investigations may produce expensive generation queries.

**Related decisions:**
- [ADR-001](ADR-001-investigation-aggregate-root.md) — Investigation is the source from which the graph is derived.
