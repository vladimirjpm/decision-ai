# ADR-006: Explainability Takes Priority Over Answer Generation

**Date:** 2026-06-27
**Status:** Accepted

---

## Context

The platform uses Large Language Models as a core component.

LLMs are optimised for generating fluent, plausible answers quickly. However, speed and fluency are not the primary goals of the Decision Intelligence Platform.

The question is which property to optimise when there is a trade-off between generating a fast answer and producing a fully traceable, explainable investigation.

## Options Considered

| Option | Pros | Cons |
|--------|------|------|
| **Answer-first** | Fast responses; familiar UX | Opaque reasoning; untraceable conclusions; the same problem the platform aims to solve |
| **Explainability-first** | Transparent; auditable; trustworthy | Slower; more complex pipeline; higher cost per investigation |

## Decision

The platform **prioritises transparent, traceable investigations** over producing the fastest possible answer.

Every conclusion must be:

- linked to supporting evidence;
- accompanied by a reasoning summary;
- reproducible independently of the model that generated it;
- challengeable by the user.

## Rationale

The primary value of the platform is decision intelligence — not conversational AI.

Users adopt this platform precisely because they cannot trust opaque answers. Optimising for speed at the expense of explainability would undermine the platform's core value proposition.

This principle applies to all future feature and architecture decisions: when speed and explainability conflict, explainability wins.

## Consequences

**Positive:**
- The platform delivers its core value proposition in every investigation.
- Conclusions can be audited, verified and challenged.
- Trust in AI-generated outputs increases over time.

**Negative / trade-offs:**
- Investigations take longer than a simple LLM query.
- Higher computational cost per investigation.
- Requires user expectation management (this is investigation, not chat).

**Design impact:**
- All new features must preserve evidence traceability.
- Performance optimisations must not sacrifice explainability.
- See [Design Principles](../Vision.md#design-principles) in Vision.

**Related decisions:**
- [ADR-010](ADR-010-investigation-execution-record.md) — operational transparency (what it took to produce a decision) is the fourth pillar of explainability, alongside Decision, Evidence and Confidence.
