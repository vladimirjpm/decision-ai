# ADR-023: Evidence Role Taxonomy — Epistemic Role Separate from Scoring Verdict

**Date:** 2026-07-04
**Status:** Proposed — Phase 0 (challenge-button copy) shipped 2026-07-04; Phase 1 not started

---

## Context

The walking-skeleton demo exposed a taxonomy gap that the synthetic corpus had
already hit three times from the other side.

**The motivating case.** In the scripted scenario, E2 ("Acme 2022 10-K —
mentions AI once, in passing") carries verdict `CONTRADICTS` against the
conclusion "AI regulation risk rose sharply after 2022." Semantically E2 is
not counter-evidence: it is the **baseline half of a temporal comparison**.
E1 proves the 2023 state, E2 proves the 2022 state; *together* they prove the
trend. A user reading the card asked, reasonably, "why was this accepted?" —
the label says the source disputes a conclusion that it actually helps
establish, and v4 charges a confidence penalty for it.

**Why the 3-valued taxonomy can't express this.** ADR-020 fixed polarity
*direction* (evidence judged against the conclusion, not the positive
hypothesis) but kept the verdict set `accepted / contradicts / rejected`.
Contrastive or comparative support has no home: filing it under `accepted`
loses the nuance ("this does not independently assert the conclusion"), filing
it under `contradicts` mislabels it and mis-scores it. The regression corpus
kept teaching this exact lesson — ent-001 (gold v2), ver-h01/ent-h01 (holdout
rotations), the review's removal of all sibling-value `regex_none` guards:
**contrastive citation is desired explainability**, and every gold rule that
punished it had to be walked back.

**The UI symptom.** The evidence-board legend added 2026-07-04 ("contradicts —
still counted, not the same as rejected") explains the *taxonomy* but is
hardcoded UI text. Per ADR-006/013 the explanation should be a projection of
data the system actually produced, not copy the frontend asserts on its behalf.

## Decision

Introduce an **epistemic role** axis on evidence, orthogonal to the scoring
verdict, delivered in three strictly separated phases. The core honesty rule,
fixed here and binding on all phases:

> **The UI must never describe a scoring treatment the formula does not
> actually apply.** While v4 counts a baseline as a negative vote, the UI says
> so. The visible mismatch between "epistemic role" and "current scoring
> treatment" is a feature — the interface itself surfaces the calibration gap
> that justifies Phase 2 — not a bug to be papered over with aspirational copy.

### New fields (engine-labeled, ADR-022 `source_authority` precedent)

| Field | Values | Meaning |
|---|---|---|
| `role` | `direct_support` \| `comparison_baseline` \| `counter_evidence` \| `context` | What function the item plays in the argument |
| `comparison_group` | optional slug (e.g. `ai-regulation-2022-vs-2023`) | Links members of one comparison; a group is an argument unit |
| `comparison_direction` | `increased` \| `decreased` \| `unchanged` | What the completed comparison shows, stated on each member |

`inclusion_reason` and `authority_reason` from the original sketch are **not**
new fields — they already exist as `reason`, `relevance_rationale`, and
`source_authority`. No duplicates.

### Phase 0 — honest challenge copy (shipped 2026-07-04)

The exclude button renamed from "Challenge — exclude it and re-run" to
**"Test conclusion without this evidence"** with the caption *"Temporarily
removes this source to measure sensitivity. It does not mark the source as
unreliable."* (WorkspacePage + GuidedCasePage). Aligns the copy with ADR-011:
a challenge is a sensitivity probe, not a reliability verdict on the source.

### Phase 1 — descriptive role, formula untouched

- Migration 0011: `evidence.role`, `evidence.comparison_group`,
  `evidence.comparison_direction` (nullable; `""`/null = pre-ADR-023 record).
- LLM prompt emits the three fields (prompt-only change, ADR-020 pattern);
  scripted engine updated so the demo is coherent (E2 →
  `comparison_baseline`, group `ai-regulation-2022-vs-2023`, `increased`).
- Evidence card shows two **separate** lines:
  - *Epistemic role:* `comparison_baseline` — the engine's claim about the
    argument, plus the existing `reason` text;
  - *Current scoring treatment:* joined deterministically from
    `conclusion.breakdown` per-source deltas (e.g. "counter-evidence, −0.12").
    No LLM-generated text about influence — the number comes from the same
    versioned function that produced the confidence.
- Board sections render from role+verdict: **Supports / Comparison context /
  Challenges / Excluded**. Sections **project** persisted data only — no
  recomputation, no inference. The hardcoded legend from 2026-07-04 is
  replaced by this projection.
- **v2/v3/v4 are not modified.** A `comparison_baseline` labeled item still
  scores exactly as its verdict dictates — in Phase 1 that may be a negative
  delta, and the UI must show that negative delta honestly.
- **No retroactive backfill.** Records created before migration 0011 have no
  role; the UI shows *"Role not recorded for this run"* — never a guessed or
  recomputed label. Same rule as `/lab`'s "—" for unpersisted checks.
- **Compatibility gate (prompt changed ⇒ LIVE re-validation).** The role
  fields ride in the same structured output as verdicts, so even a
  "descriptive-only" prompt change can shift evidence labeling. Before Phase 1
  is called done: (1) `--replay` sanity, $0 — confidence must be bit-identical
  (v4 untouched). **Any** replay difference (verdict, accepted/contradicts
  labels, confidence, follow-up usage) must be reported before requesting LIVE
  approval — it signals accidental scoring/deserialization breakage. And a
  *passing* replay is NOT compatibility evidence: replay never calls the LLM,
  so it is structurally blind to prompt effects — only the LIVE run tests the
  new prompt; (2) full dev LIVE, `--diff adr022-gold9`, **24/24 required**;
  (3) the passing run is saved under its own tag
  (`adr023-phase1-compat`) — **the accepted `adr022-gold9` baseline file is
  never overwritten**; it remains the ADR-022 milestone, the new tag is the
  Phase 1 compatibility baseline; (4) aggregate-only holdout run (no
  `--details`), since prompt changes are exactly what the holdout discipline
  exists for; (5) ledger entry in `backend/tests/eval/README.md`. No gold
  edits in Phase 1 — the corpus only verifies nothing regressed.

### Phase 2 — comparison-aware confidence (separate gate, own decision)

A complete comparison group whose direction matches the conclusion votes as
**one supporting argument**: the baseline stops counting as an independent
negative vote, and the pair contributes support the way corroboration does.
Explicitly out of Phase 1 because it changes confidence semantics; entry
conditions:

1. Phase 1 field quality observed on live runs first — `role` is
   self-reported by the same engine being explained (same trust caveat as
   `source_authority`, named here as there);
2. New gold cases in the ADR-019 corpus covering comparison groups (a trend
   question with baseline+endpoint docs; a trap where the baseline is
   mislabeled `counter_evidence`); dev must return to 0 FAIL before any
   holdout spend;
3. One LIVE re-baseline per the ledger rules (~$4), replay-checked first.

### Demo consequence (accepted, not deferred silently)

The scripted beat "exclude E2 → lone counter-signal removed → confidence
rises" survives Phase 1 unchanged and **dies in Phase 2** (a baseline that no
longer votes negatively cannot produce that delta). Before Phase 2 lands, the
catalog needs a genuine counter-evidence source — same tier, actually
disputing the conclusion — or the demo's challenge beat shifts to E3/E5
includes. This is a catalog edit, not a domain change.

## Consequences

**Positive:** explanation becomes a projection of engine output, not frontend
copy (ADR-006/013); the role/treatment split makes the UI a live detector of
formula-vs-semantics gaps; completes ADR-020 at the taxonomy level; comparison
groups give Phase 2 something to *strengthen*, not merely un-penalize.

**Negative / trade-offs:** two more engine-labeled fields whose quality is
unverified at introduction; Phase 2 is a confidence-semantics change with a
full regression-cycle cost; the walking-skeleton catalog needs editing to keep
a real counter-signal; three-phase delivery means the mismatch line
("baseline, scored as counter-evidence") is user-visible for the whole of
Phase 1 — deliberately.

## Related

- [ADR-006](ADR-006-explainability-first.md) — explanation must be the system's own output
- [ADR-011](ADR-011-challenge-taxonomy.md) — challenge as evaluated input; Phase 0 copy aligns
- [ADR-013](ADR-013-confidence-presentation-modes.md) — frontend projects, never asserts
- [ADR-018](ADR-018-confidence-model-v3.md) / [ADR-022](ADR-022-confidence-model-v4.md) — versioned-model discipline Phase 2 must follow; `source_authority` precedent for engine-labeled fields
- [ADR-020](ADR-020-verdict-relative-evidence-polarity.md) — fixed polarity direction; this ADR fixes polarity *vocabulary*
- [ADR-019](ADR-019-controlled-regression-corpus.md) — the gate Phase 2 must pass
