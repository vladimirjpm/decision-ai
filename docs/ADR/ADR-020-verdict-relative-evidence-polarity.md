# ADR-020: Verdict-Relative Evidence Polarity

**Date:** 2026-07-04
**Status:** Implemented + validated live (2026-07-04). Post-fix dev re-baseline
(Opus 4.8, 21 cases): 8→16 PASS on gold v1 with 0 regressions; 17/21 PASS · 0
FAIL · 4 XFAIL after gold v2 (ent-001 contrastive-support correction; neg-001
xfail — v3 lacks source-authority weighting, new v4 candidate). Confidence
formulas unchanged, as decided.

---

## Context

The first LIVE baseline of the controlled regression corpus (ADR-019, 2026-07-03,
Opus 4.8, 21 dev cases) surfaced one bug behind 8 of the 11 failures: **every
question whose correct answer is negative crashed investigation creation** with
`UnsupportedEvidenceError: supporting evidence <id> is not accepted (contradicts)`
(negation, authority-conflict, false-premise and one multi-hop case).

Root cause is a frame mismatch between two halves of the reasoning contract
(`infrastructure/reasoning/llm_prompt.py`):

- Step 2 defines evidence verdicts **relative to a hypothesis**: `accepted` =
  "supports a hypothesis", `contradicts` = "cuts against it".
- Step 4 defines `supporting_chunk_ids` **relative to the conclusion**: "the
  accepted evidence that backs the verdict".

For a question like *"Is the XR-2 approved below −10 °C?"* the model forms the
positive hypothesis ("XR-2 is approved…"), honestly labels the engineering
directive `contradicts` (it refutes the hypothesis), concludes "No, not
approved", and cites the directive as support of that conclusion — at which
point the domain invariant (`Investigation.complete()`: every supporting id
must be `ACCEPTED`) aborts the aggregate. The invariant is right; the two
frames it reconciles are inconsistent.

A second symptom of the same mismatch: when a negative verdict *survived*
(neg-001), the confidence model scored the decisive directive as contradiction
and depressed confidence to 0.30 — the verdict's own foundation counted
against it. Same for ver-001 (0.41): the superseded v1 fact scored as
contradiction of a conclusion it doesn't actually contradict (it's stale, not
opposing).

## Decision

**Evidence verdicts are relative to the chosen conclusion, not to a positive
hypothesis.** The reasoning contract becomes:

- `accepted` — supports the conclusion, whatever its polarity. The decisive
  fact behind a negative answer ("not approved", "not certified", "premise
  false") is `accepted`.
- `contradicts` — on-topic evidence that cuts against the conclusion.
- `rejected` — off-topic or too weak to use (unchanged).

The reasoning order in the prompt changes accordingly: hypotheses → weigh the
chunks → **commit to a conclusion** → label every chunk relative to that
conclusion → list the accepted chunks that back it. `hypothesis_id` keeps its
meaning (which hypothesis a chunk bears on) — only the polarity frame of the
verdict labels moves.

### What deliberately does NOT change

- **Domain invariant** (`supporting ids must be ACCEPTED`) — it was correct;
  the prompt now feeds it consistent data.
- **Confidence models v2/v3** — they already treat `accepted` as support of
  the conclusion and `contradicts` as evidence against it. Under the new
  frame those semantics become true, so negative verdicts get properly
  *supported* confidence with zero formula changes. This is the "fix
  confidence" half of the bug falling out of the contract fix.
- **Structured-output schema** — same three-value enum.
- **Challenge mechanics (ADR-011)** — forced include/exclude are chunk-level
  reasoning directives, orthogonal to polarity.
- **ScriptedReasoningEngine** — its hardcoded scenario has a positive
  conclusion, where hypothesis-relative and conclusion-relative frames
  coincide.

## Consequences

- Negative/false-premise questions can complete investigations; their
  confidence reflects the strength of support for the actual answer.
- Old runs are untouched (investigations immutable, ADR-004; stored model
  versions preserved). The ADR-019 replay baseline
  (`regression-baseline-v3-opus-2026-07-03.json`) remains the "before"
  snapshot; a new LIVE dev run is required after this change (the LLM's
  evidence labels change, so replay cannot verify the fix).
- "Contradicts" now genuinely means *evidence against the conclusion* — the
  Balance presentation mode (ADR-013) and challenge UX read more honestly.
- Watch item: for genuinely contested questions the model must not launder
  counter-evidence into `rejected` to make its conclusion look clean; the
  prompt keeps an explicit instruction that on-topic counter-evidence must be
  labeled `contradicts`, and the regression corpus's authority-conflict cases
  guard the accepted/forbidden split.

### Addendum 2026-07-04 — polarity drift on false premises (confirmed, fixed)

The watch item fired: on false-premise questions phrased as "why / by how
much did X happen?" the model intermittently (2 of 3 LIVE runs on fp-002)
rejected the premise while labeling the refuting chunks relative to the
*premise* instead of its conclusion — leaving the conclusion with zero
accepted support and aborting on `ConclusionWithoutEvidence`. External
review classified this as a system defect (gold unchanged; a new level-0
invariant pins `false_premise ⇒ accepted_min ≥ 1`). Fix: an explicit FALSE
PREMISES rule in the system prompt — premise-refuting chunks SUPPORT the
premise-rejecting conclusion and must be `accepted` and cited. Prompt-only,
consistent with this ADR's original decision.
