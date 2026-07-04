# ADR-022: Confidence Model v4 — Derivative Dedup, Authority Weighting, Monotonic Support

**Date:** 2026-07-04
**Status:** Accepted, implementation in progress

---

## Context

The controlled regression corpus (ADR-019) pinned one remaining family of
calibration gaps, all in the confidence model:

1. **Derivative sources counted as independent** (dup-001/002, dup-h01,
   xfail): a press release plus two syndicated wire copies of it clear v3's
   `document_id` grouping as three independent documents → 0.99 confidence on
   what is really ONE voice. ADR-018 explicitly scoped this out ("grouping is
   a proxy for independence") and named it the open problem.
2. **No source-authority weighting** (ex-neg-001, auth-001 @0.28): a forum
   anecdote's contradiction weighs exactly as much as an official engineering
   directive's support. ADR-007/018 both flagged the weight axis ("authority
   scales a voice") as a future revision.
3. **The weak-support cliff survived v3** (auth-001): ADR-018 Decision §1
   specified monotonic support — "accepted evidence never lowers confidence
   merely for being weak" — but v3 kept the per-chunk `WEAK_PENALTY` for
   accepted evidence below `relevance 0.6`. Live consequence: two honest
   "defer to engineering directives" spec chunks at relevance 0.5 subtract
   0.40 from a perfectly supported verdict (auth-001: conf 0.28 on a correct,
   directive-backed answer).

Measured input (2026-07-04, recorded dev evidence, $0): syndicated copies'
accepted excerpts sit at token-containment 0.93–1.00 of each other; genuine
cross-document corroboration in different wording (ctl-001 spec vs press)
sits at 0.50. The separation is wide; a 0.9 threshold is not a knife-edge.

## Decision

**Confidence Model v4** = v3's grouping/cap architecture plus three changes,
each independently testable. The registry/versioning discipline is unchanged:
v2/v3 stay frozen, old runs keep their stored version, v4 is selected forward
via `DECISIONAI_CONFIDENCE_MODEL_VERSION`.

### 1. Independence by cluster, not by document_id

Accepted and contradicting evidence is clustered by union-find: two items
share a cluster when they come from the same `document_id` **or** their
stored excerpts overlap at token-containment ≥ `DERIVATIVE_CONTAINMENT`
(0.9, measured; containment = |A∩B| / min(|A|,|B|) over word tokens, so a
short quote inside a longer copy still matches). A cluster is ONE voice:
within-cluster chunks decay exactly like v3's within-document chunks
(`WITHIN_DOC_DECAY`), the independent-voice count for the single-source cap
(`SINGLE_SOURCE_CAP`) counts support clusters, and derivative rows say so in
the breakdown ("counted with <doc> — near-identical excerpt").

Pure domain: excerpts are already part of `EvidenceRef` (ADR-003 snapshot),
so v4 replays over recorded evidence for $0 — no embeddings, no LLM, no
schema change for this half.

Known, accepted side effect: identical boilerplate in sibling documents
(spec-atlas-7/9 "observe all current engineering directives…") clusters as
one voice. That is the invariant's safe error (ADR-018: under-counting is
the trust-first direction) — a repeated template sentence is not independent
corroboration.

### 2. Source-authority weighting

Every evidence contribution (support AND contradiction — symmetric: a forum's
support is as weak as its attack) is scaled by an authority weight:

| label | weight |
|---|---|
| `official_policy` | 1.00 |
| `specification` | 1.00 |
| `internal_memo` | 0.90 |
| `press_release` | 0.70 |
| `news_report` | 0.70 |
| `forum_post` | 0.40 |
| (unknown / empty) | 1.00 |

The **label is proposed by the reasoning engine** (new
`EvidenceRef.source_authority`, structured-output field judged from the chunk
text, exactly like `relevance`); the **weights are versioned domain
constants** — same split as everywhere else: the engine proposes, the domain
computes deterministically (ADR-007). Unknown/absent labels weigh 1.00 so v4
degrades gracefully on pre-v4 evidence (replay validates dedup + monotonic
halves without labels).

### 3. Monotonic support (completes ADR-018 §1)

The `WEAK_PENALTY` cliff is gone in v4: every accepted chunk contributes
`SUPPORT_WEIGHT × relevance × authority × decay ≥ 0`. Dilution-by-override
(the penalty's original intent) remains out of the model until the data can
distinguish a user override from a natural accept (ADR-018 §3, unchanged).

## Consequences

- dup-*: one press cluster → single-voice cap → 0.65 (medium) instead of
  0.99. The xfails come off after replay confirms.
- auth-001-family: directive support at full weight, forum contradiction at
  0.4, no weak penalty → correct authoritative verdicts stop sitting in the
  low band.
- Confidence rises broadly wherever v3's weak penalty fired on honest
  mid-relevance evidence; every dev case is re-checked by $0 replay before
  the version default flips, and gold bands pinned under v3's blindness are
  corrected with justification (the ADR-019 ledger records each).
- Cases whose entire support is one syndicated cluster (fp-002) drop to the
  single-voice cap — that IS the honest number for one independent voice.
- New `source_authority` column on evidence (migration 0010), engine schema +
  prompt addition; scripted engine untouched (empty label = neutral weight).
- The breakdown (ADR-006) gains explicit dedup/authority rows so "why X%?"
  stays answerable; the authority table is versioned in domain constants,
  never fetched from config.

## Related

- ADR-018 — v3, the architecture v4 extends; §1 (monotonic) now implemented
- ADR-007 — engine-proposes / domain-computes split; the versioning registry
- ADR-019/020/021 — the corpus + fixes that isolated this gap family
