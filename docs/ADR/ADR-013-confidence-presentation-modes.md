# ADR-013: Confidence Presentation is a Projection, Not a Recomputation

**Date:** 2026-06-28
**Status:** Accepted

---

## Context

A lone "Confidence: 80%" is hostile to this product's DNA (contestability, strict
traceability, procedural honesty — see
[ProductDifferentiation.md](../ProductDifferentiation.md)): it reads as a
calculator, not a court record, and invites "why 80, not 90?" about hidden
weights. There are several legitimate ways to *show* the same decision — a
percentage + band, a balance of supporting vs contradicting evidence, or a
procedural verdict status.

We want those to be **interchangeable display options**, switchable by the user,
without ever changing the substance of the decision. The risk to guard against is
the frontend quietly growing its own decision logic — e.g. recomputing a number a
different way per view — which would create a second, divergent source of truth.

## Decision

**The under-the-hood decision logic is singular and authoritative; presentation
is plural and swappable.** The architectural rule, enforced by convention and
stated in code:

> **Frontend may derive presentation summaries from the investigation response,
> but it must not independently recompute the decision or confidence model.**

Concretely:

1. The backend remains the only place the decision and confidence are computed
   (the domain `confidence_model`, persisted on the `Conclusion`). **No backend
   change** for this ADR.
2. A single pure function, `projectAssessment(investigation)`, reads only what the
   response already contains (`conclusion.confidence`, `conclusion.breakdown`,
   evidence verdicts) and **formats** it — bands, plain-language labels, counts,
   a verdict status. It never re-runs the weighting math or invents a different
   number. This is the same "view is a projection" principle as
   [ADR-002](ADR-002-decision-graph-generated-view.md), applied to confidence.
3. Every presentation mode consumes the result of that projection
   (`ProjectedAssessment`) **and nothing else**, so modes cannot diverge in how
   they read the decision.
4. Modes are kept in code and selected by a parameter (a registry +
   user-switchable setting, persisted in `localStorage`, default in config).
   Adding a mode = one file in `modes/` + one registry line; nothing else is
   touched, and nothing is thrown away.

## Implementation

```
frontend/src/components/confidence/
  projectAssessment.ts   # the ONLY derivation: response -> ProjectedAssessment
  types.ts               # ProjectedAssessment, ConfidenceMode contracts
  config.ts              # MODES registry + DEFAULT_MODE
  ConfidenceView.tsx     # dispatcher (registry + active mode)
  ConfidenceModeSelector.tsx
  modes/
    PercentageView.tsx   # "85% · High" + breakdown + Show calculation details
    BalanceView.tsx      # balance bar + "N supporting / M contradicting"
    VerdictView.tsx      # "Verdict: Conditional Support · contested by 1"
```

The rule is restated as the header docblock of `projectAssessment.ts` so it is
visible at the exact place it could be violated.

## Consequences

**Positive:**
- One decision logic, many honest ways to see it — directly serves the product
  thesis (substance is fixed; the skin is configurable).
- A new view never risks creating a second source of truth, because it cannot
  recompute — it can only re-render the projection.
- Cheap, presentation-only: no model or backend change.

**Negative / trade-offs:**
- The "do not recompute" rule is enforced by convention (code comment +
  single-projection design), not by the compiler. Reviewers must hold the line.
- A genuinely new *metric* (e.g. Coverage / Consistency / Source Authority as a
  factor scorecard) is **not** a presentation mode — it would require new derived
  facts and belongs to a future confidence `v3`, not here.

## Related

- [ADR-002](ADR-002-decision-graph-generated-view.md) — views are projections of
  the aggregate, not independent sources of truth.
- [ADR-006](ADR-006-explainability-first.md) — presentation must serve
  explainability, not obscure it.
- [ProductDifferentiation.md](../ProductDifferentiation.md) — confidence is one
  output; its display is configurable, its logic is not.
