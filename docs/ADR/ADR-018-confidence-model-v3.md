# ADR-018: Confidence Model v3 — Monotonic Support, Grouped Evidence

**Date:** 2026-07-01
**Status:** Implemented + validated (2026-07-01) — default for new runs

---

## Validation status (2026-07-01)

Implemented in `domain/confidence_model.py` (`assess_confidence_v3`, version `"v3"`),
selectable via `DECISIONAI_CONFIDENCE_MODEL_VERSION` (default v3 for new runs; old runs keep
their stored version, never recomputed). Support **and** contradiction are grouped by
`document_id` with within-document diminishing returns; single-independent-source cap 0.65.

Validated on multiple evidence structures, not just the motivating bug:

- **Deterministic unit tests** (`tests/test_confidence_model_v3.py`): single-doc cap; two docs
  clear the cap; within-doc diminishing (support and contradiction); equal strong support vs
  contradiction → stays neutral (~0.50), i.e. confidence does not go high on supporting count
  alone; weak-only → below prior; breakdown reconciles to score with the cap row.
- **Live before/after** on paraphrases (real Opus, same evidence scored under v2 and v3):
  - `calibration_variants` (weak/single-source): v2 high-band **5/5** → v3 **0/5** (flat 0.65).
  - `factual_reliable_symptoms` (strong/multi-doc): v3 keeps high-band **4/5** (0.98–0.99);
    the one medium was the cap firing correctly on a run with a single strong-support document.

Two proved properties: weak corpus / one independent document → confidence limited; strong
corpus / several independent documents → confidence preserved. Cross-document *derivative*
independence (documents derived from one primary) is **out of scope** — v3 only sees
`document_id`, not a provenance graph.

---

## Context

`ConfidenceModel v2` ([ADR-007](ADR-007-confidence-model-v2.md)) was designed and tuned
against the **scripted** engine, where the set of possible evidence was fixed and an
"accepted-but-weak" source only ever arose one way: the user force-included a source the
system had previously rejected (the challenge mechanic, [ADR-011](ADR-011-challenge-taxonomy.md)).
Under that assumption, the `WEAK_PENALTY` (a fixed −0.20 for any accepted source with
`relevance < STRONG_THRESHOLD`) was defensible — "you insisted on including weak evidence,
so it dilutes the conclusion rather than strengthening it."

The live Phase 5 runs (2026-07-01, real Long-COVID corpus, Opus 4.8 — see
[project memory / OpenQuestions](../OpenQuestions.md)) broke that assumption. Two calibration
weaknesses surfaced:

**1. `WEAK_PENALTY` is applied to the wrong case.** With a real LLM, "accepted + weak" is
now the model's *normal* output — Opus honestly accepts a genuinely-relevant-but-not-strong
source at `relevance ≈ 0.55`. That is **not** a user override. The two cases are semantically
different but indistinguishable in the current data model (both are just `ACCEPTED` with
`relevance < 0.6`), so v2 penalises normal mid-relevance evidence as if the user had forced
it in. On eval question #4, five such sources dragged confidence from ~0.99 down to 0.55 —
the answer was *lowered* by including relevant supporting evidence.

**2. Single-document over-counting.** v2 sums each accepted source's contribution
independently. Multiple chunks from the *same paper* (e.g. three chunks from one nihpp
review) count as three independent confirmations, inflating confidence to the 0.99 cap. The
number of independent sources is smaller than the number of chunks.

These are two symptoms of one structural gap: **v2 treats evidence as a flat, independent,
linear sum**, with a threshold cliff standing in as a crude brake. Notably, the `WEAK_PENALTY`
was *accidentally* acting as that brake — removing it naively would push more results to the
0.99 cap, trading one calibration bug for a worse version of the other. The two issues must
be fixed together.

## Guiding invariant

> **Evidence volume must not be mistaken for independent corroboration.**

The unit of evidential weight is the independent source, not the text span. The number of
chunks, pages, or the length of a document is not a valid proxy for the number of independent
confirmations. A 100-page paper and a 2-page paper of equal authority carry comparable weight;
the 100-page paper does not get 50× the vote because it produced 50× the chunks.

This is a **count** invariant (how many independent voices), and is orthogonal to the
**weight** axis (how authoritative each voice is — source tier, which ADR-007 flagged for a
future revision). They compose: authority scales a voice; independence decides how many voices
there are. Do not conflate them — a 10-K vs a blog post is an authority difference, not an
independence one.

**Why it is an invariant, not a mechanism:** stating it this way defends the architecture
against a whole class of failures at once — text-padding to inflate confidence, and
retrieval-volume bias (a long, keyword-dense document yielding many chunks would otherwise
tilt the verdict toward itself regardless of authority). Any aggregation change must preserve
it; `document_id` grouping (Decision §4) is one implementation, not the principle itself.

**Honest limit — grouping is a proxy for independence, not independence.** `document_id`
grouping only catches *intra-document* duplication. Two *different* documents can still be
non-independent: two meta-analyses pooling the same primary studies, a systematic review and
a primary study it includes, two papers from the same lab, a citation cascade. True
independence (shared underlying data, citation overlap, shared authorship) is hard — possibly
not solvable automatically — and v3 does **not** claim to solve it. The proxy deliberately
errs toward **under-counting** (one document = one voice, even when it genuinely contains
several independent findings). For a trust-first platform under-counting is the safe error:
better to be less confident than falsely confident. Correlated-source independence is left as
an explicit open problem, not silently assumed away.

## Decision

Define **Confidence Model v3** with the following direction. v3 is *specified* here, not yet
built — see Constraints.

### 1. Monotonic support, no threshold cliff

Every accepted source contributes a **small non-negative** amount scaled by relevance —
a source at `relevance 0.55` gives a small plus, a source at `0.9` gives a larger plus.
No hard `STRONG_THRESHOLD` boundary at which an accepted source flips from + to −.
**Accepted evidence never lowers confidence** merely for being weak.

### 2. Penalty only for genuine counter-signal

A negative contribution comes only from evidence that actually argues against the
conclusion — `contradicts` (and, later, explicitly flagged low-quality / stale sources).
"Weak but on-topic and accepted" is not a counter-signal and does not subtract.

### 3. Dilution belongs to the override case, not the model's judgment

The original `WEAK_PENALTY` intent — "the user force-included a source the system rejected,
so dilute" — is legitimate but belongs to the **challenge** path, keyed off the fact that it
was a user override ([ADR-011](ADR-011-challenge-taxonomy.md)), not off a low relevance score
the LLM itself assigned. v3 must distinguish "user override include" from "model natural
accept" in the data before applying any override-dilution; until it can, it applies none.

### 4. Diminishing returns / grouping (serves the Guiding invariant)

The concrete realisation of the "independent source, not text span" invariant. Replace the
linear sum with a **saturating** contribution: each additional supporting source adds less
than the previous one, and sources are **grouped by `document_id`** so N chunks from one paper
count as one strengthening voice with decaying per-chunk contribution, not N independent
confirmations. This single change addresses both symptoms — weak sources give a small plus
without runaway stacking, and same-document chunks stop over-counting.

`document_id` grouping is the tractable proxy, with the known limit stated in the Guiding
invariant: it does not detect *cross*-document correlation (shared primary studies, same lab).
That deeper independence check is out of scope for v3 and tracked as an open problem.

### 5. v2 stays frozen for existing runs

v2 is **not** edited. Every stored conclusion carries `confidence_model_version` ([ADR-007](ADR-007-confidence-model-v2.md)),
so old runs keep reproducing their v2 score exactly. v3 is a new version selected forward;
the two coexist and can be compared (the versioning was built for precisely this — calibration
and v1-vs-v2-vs-v3 comparison, which is also what [ADR-016](ADR-016-decision-regression-lab.md)
consumes).

## Constraints (process — deliberately "ADR now, code later")

- **Do not implement v3 during a demo or mid-run.** `ConfidenceModel` is a versioned domain
  invariant; a casual edit breaks reproducibility of every prior investigation.
- **Implement only after a series of live runs** across the full eval-question set (and other
  domains), so the exact weights, saturation curve, and grouping rule are tuned against real
  cases rather than guessed. This ADR fixes the *direction*; the numbers come from data.
- v3 lands as its own `MODEL_VERSION = "v3"` with its own tests, alongside v2.

## Consequences

**Positive:**
- Accepted supporting evidence can never lower confidence — removes the counter-intuitive
  "adding relevant evidence made the system less sure" behaviour.
- Same-document over-counting is fixed by the same mechanism (grouping + saturation).
- v2 runs stay reproducible; v3 is comparable against v2, feeding ADR-016.

**Negative / trade-offs:**
- Saturating aggregation is less trivially explainable than a flat sum — the "why X%?"
  breakdown (ADR-006/007) must render decaying/grouped contributions legibly, or the
  transparency win is lost.
- Requires a data-model change to distinguish user-override includes from model accepts
  (item 3), or an explicit decision to drop override-dilution for now.
- Tuning the saturation curve is a judgment call that needs real cases — hence the
  "code later" constraint.

## Related

- [ADR-007](ADR-007-confidence-model-v2.md) — v2, the model this supersedes going forward (v2 stays for old runs)
- [ADR-006](ADR-006-explainability-first.md) — the "why X%?" breakdown v3 must keep legible
- [ADR-011](ADR-011-challenge-taxonomy.md) — the override case the WEAK_PENALTY actually belonged to
- [ADR-016](ADR-016-decision-regression-lab.md) — consumes model-version comparison; confidence deviation is one of its metrics
- [OpenQuestions.md](../OpenQuestions.md) — where the two findings were first logged
