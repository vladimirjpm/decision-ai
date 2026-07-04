# ADR-005: Branching is a Core Platform Capability

**Date:** 2026-06-27
**Status:** Accepted

---

## Context

Users will want to challenge conclusions, include rejected evidence, change assumptions, or explore alternative hypotheses after an investigation completes.

These actions must not overwrite the original investigation (see ADR-004).

The question is how to model this exploration capability at the domain level.

## Options Considered

| Option | Pros | Cons |
|--------|------|------|
| **No branching — rerun from scratch** | Simple; no branch management | Original context lost; expensive re-ingestion; no comparison possible |
| **Annotations on existing investigation** | Lightweight; single object | Annotations mix with canonical results; hard to compare cleanly |
| **First-class Investigation Branches** | Explicit; comparable; preserves original | Requires branch lifecycle management; UI complexity |

## Decision

Every meaningful user challenge creates a first-class **Investigation Branch**.

A branch:

- inherits the context of the original Investigation;
- diverges at the point of the challenge;
- evolves independently;
- can be compared against the original or other branches.

## Rationale

Alternative investigation paths must coexist without replacing previous conclusions.

Branching as a first-class concept enables:

- transparent comparison of different reasoning paths;
- validation of conclusions by exploring alternatives;
- clear history of how user challenges shaped the investigation.

This is the core mechanism by which the platform becomes interactive rather than static.

## Consequences

**Positive:**
- Multiple investigation paths can be compared side by side.
- Original investigation is always preserved and reproducible.
- User challenge history is explicit and auditable.

**Negative / trade-offs:**
- Branch proliferation requires a management strategy (naming, archiving, merging).
- Comparison UI must handle potentially divergent evidence sets.

**Open questions:**
- See [Open Questions — Branching](../OpenQuestions.md#branching): inheritance model, merge capability, comparison as a core feature.

**Related decisions:**
- [ADR-004](ADR-004-immutable-investigations.md) — immutability makes branching the only valid way to evolve a completed investigation.
