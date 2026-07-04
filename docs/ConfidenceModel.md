# Confidence Model

How the platform turns evidence into a confidence score, and why the number is
what it is. Explainability is the whole point (ADR-006): a user must be able to
ask "why X%?" and get a real, reproducible answer.

---

## v1 — current working implementation

Status: **in use** (powers the demo / walking skeleton).

A single deterministic formula in the domain
(`backend/app/domain/confidence_model.py`, `assess_confidence`). Pure function,
no LLM, no randomness — same input always yields the same score and breakdown.
Computed by the domain and called from the application use-case `_finalize`;
the conclusion's `breakdown` is persisted (`conclusions.breakdown`).

```
confidence = 0.45  (base)
           + 0.28 × relevance   per strong accepted source (relevance ≥ 0.6)
           − 0.28 × relevance   per contradicting source
           − 0.20               per weak accepted source (relevance < 0.6)
           rejected sources are excluded (no effect)
           clamp to [0, 1]
```

Example (demo question):

```
Starting point                                  +0.45
Supports — Acme 2023 10-K (rel 0.90)            +0.252
Contradicts — Acme 2022 10-K (rel 0.50)         −0.14
Supports — Globex 2023 10-K (rel 0.85)          +0.238
─────────────────────────────────────────────────────
Total                                            0.80
```

Including the previously rejected weak source E3 adds a −0.20 line → 0.60. This
is what the UI shows behind the "why?" link on the conclusion's confidence.

**Known limitation:** `relevance` conflates two different things — how on-topic
a source is, and how trustworthy it is. v1 cannot express "rests on a single
document" or "data is stale".

---

## v2 — proposed design (architectural direction)

Status: **proposed** (see [ADR-007](ADR/ADR-007-confidence-model-v2.md)). Not
implemented. Direction is fixed; v1 stays in use until v2 is built.

Confidence becomes a **weighted aggregation of independent named factors**, each
a pure function returning a sub-score in [0, 1] plus a one-line rationale.

### Data v2 needs

Split v1's `relevance` and add per-evidence fields (data additions, not
architectural change):

- `relevance` — is the source on-topic (kept);
- `reliability` — can the source be trusted (10-K > voluntary report > news);
- `published_date` — for recency;
- `issuer` and `source_type` — for diversity.

### Factors

| Factor | Measures | Deterministic computation (proposed) |
|--------|----------|--------------------------------------|
| Evidence Quality | source reliability | relevance-weighted mean of `reliability` over accepted |
| Evidence Coverage | enough data? | `min(1, n_supporting / target)` (e.g. target = 3) |
| Evidence Agreement | sources agree? | `support_w / (support_w + contra_w)`, weight = relevance × reliability |
| Source Diversity | not one document? | `distinct_issuers / target`; single source → hard cap (e.g. 0.3) |
| Recency | freshness | decay by age of newest/mean source vs an "as-of" date |
| Contradiction Penalty | strength of contradictions | scaled contra weight; applied as a downward multiplier |

### Composition

```
positive = weighted_mean(Quality, Coverage, Agreement, Diversity, Recency)
final    = positive × (1 − ContradictionPenalty)
clamp to [0, 1]
```

Breakdown for the UI: per factor — sub-score, weight, contribution, rationale —
plus the final. "Why X%?" becomes a six-axis explanation.

### Versioning

The conclusion records `confidence_model_version`. Old investigations stay
reproducible, and v1 vs v2 can be compared on the same question (fits the
branching/comparison model, ADR-005).

### Where it will live (per ADR-008)

```
domain/confidence/
  model.py            # ConfidenceModel: runs factors, aggregates
  factors/            # one file per factor (quality, coverage, ...)
    base.py           # Factor interface + FactorResult
```

The ConfidenceModel is the first member of the Analyzer pipeline
([ADR-008](ADR/ADR-008-analyzer-pipeline.md)).

### Naming note for implementation

Done: the v1 breakdown line is named `ConfidenceContribution` (renamed from the
original `ConfidenceFactor`). The name `ConfidenceFactor` is reserved for the v2
scoring dimension (the strategy), so there is no name collision when v2 lands.

---

## Open questions for v2

- Factor weights (a product/calibration decision).
- The single-source diversity cap value.
- Whether Recency matters in the first domain (annual reports have a specific
  freshness profile) or should be weighted low there.
