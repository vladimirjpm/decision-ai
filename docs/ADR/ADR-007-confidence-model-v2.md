# ADR-007: Confidence is a Weighted Set of Explainable Factors

**Date:** 2026-06-27
**Status:** Implemented (v2 is the working model). Superseded going forward by
[ADR-018](ADR-018-confidence-model-v3.md) (v3, Proposed) — v2 stays frozen for existing runs;
its `WEAK_PENALTY` and flat-sum aggregation are the two behaviours v3 revises.

---

## Context

Confidence is the number the platform attaches to every conclusion. For a
Decision Intelligence platform it cannot be a magic value — a user must be able
to ask "why 80%?" and get a real, reproducible answer (ADR-006, explainability-first).

The current implementation (v1, see [ConfidenceModel.md](../ConfidenceModel.md))
is a single deterministic formula: base + per-evidence support/penalty. It is
explainable and good enough for the demo, but it conflates topicality and source
trust into one `relevance` number and cannot express richer notions like "the
conclusion rests on a single document" or "the data is stale".

The question is how confidence should be structured so it can grow into genuine
Decision Intelligence without becoming an unmaintainable formula.

## Decision

Confidence is computed as a **weighted aggregation of independent, named
factors**, each a pure deterministic function returning a sub-score in [0, 1]
plus a human-readable explanation.

v2 factors:

| Factor | Measures |
|--------|----------|
| Evidence Quality | reliability of the accepted sources |
| Evidence Coverage | whether there is enough data to conclude |
| Evidence Agreement | how well sources agree |
| Source Diversity | whether the conclusion rests on more than one document/issuer |
| Recency | how fresh the supporting data is |
| Contradiction Penalty | strength of contradicting evidence |

Composition (proposed):

```
positive = weighted_mean(Quality, Coverage, Agreement, Diversity, Recency)
final    = positive × (1 − ContradictionPenalty)
clamp to [0, 1]
```

Each factor contributes a line to the breakdown: its sub-score, weight,
contribution, and a one-line rationale.

The model is **versioned**: the conclusion records which confidence-model
version produced its score (e.g. `confidence_model_version`), so old
investigations stay reproducible and v1 vs v2 can be compared on the same
question.

## Rationale

- **Explainability scales.** "Why 80%?" becomes a breakdown across six named
  axes instead of an opaque number — this is the core product value.
- **Open/Closed.** Adding or tuning a factor is adding/editing one small unit;
  existing factors are untouched. The formula does not rot as the platform grows.
- **Separation of concerns.** Each factor encodes one idea, testable in isolation.
- **Reproducibility.** Deterministic factors + a recorded model version keep
  every past score verifiable (ADR-004).

This requires separating two things v1 merged: `relevance` (is the source
on-topic) and `reliability` (can the source be trusted), plus adding source
date, issuer, and type. These are data additions, not architectural changes.

## Consequences

**Positive:**
- Confidence becomes a first-class, inspectable part of the decision.
- New dimensions (e.g. a future "freshness" or "regulatory-source" factor) drop
  in without touching existing logic.
- v1 and v2 can run side by side for comparison.

**Negative / trade-offs:**
- Requires richer evidence data (reliability, date, issuer, type).
- Weights and thresholds need calibration and become product decisions.
- More moving parts than the v1 single formula.

**Scope guard:**
- v1 stays the working implementation for the demo / walking skeleton.
- v2 is a direction, not a task; it is not part of the current walking skeleton.

**Related decisions:**
- [ADR-006](ADR-006-explainability-first.md) — explainability is the reason this exists.
- [ADR-008](ADR-008-analyzer-pipeline.md) — the ConfidenceModel is one analyzer in the pipeline.
- [ConfidenceModel.md](../ConfidenceModel.md) — full v1 + v2 detail.
