# Controlled regression corpus (ADR-019)

Synthetic corpus about a **fictional** company (Meridian Dynamics) with a truth
layer authored separately from the document text. Purpose: after changing the
embedding model, chunking, reranker, prompt, LLM, or confidence logic,
mechanically detect wrong verdicts, citations of superseded documents, and
high confidence without sufficient evidence. See
[ADR-019](../../../../docs/ADR/ADR-019-controlled-regression-corpus.md).

## Files

- `corpus/*.md` — 14 documents. **FROZEN**: text may be LLM-drafted, but once
  committed it is never regenerated. Every gold expectation anchors to exact
  fact sentences inside these files.
- `manifest.json` — truth layer part 1: per-document metadata + **fact
  anchors** `{id, scope, text, effective_date?, superseded_by?, corroborates?}`.
- `gold.json` — truth layer part 2, DEV split (21 cases: 4 positive controls +
  2 per trap category, plus `auth-002`, the natural-retrieval twin of
  `auth-001` — same trap, forum doc not pinned into top-k, so end-to-end
  find-and-discard is measured separately from the reasoning-only variant).
- `gold_holdout.json` — HOLDOUT split (8 cases, 1 per trap category).
- `test_synthetic_integrity.py` — level 0, deterministic, CI. Reconciles the
  declarations: fact strings appear exactly once (raw file AND exactly one
  ingested chunk); supersession chains are same-scope, forward-in-time,
  acyclic; ≤1 current fact per scope; gold↔manifest cross-refs resolve;
  `expected_scope_absent` scopes are genuinely absent.

## Gate runs — use the wrapper, not the runner directly

`scripts/run_regression_gate.py` (repo root: `backend/scripts/`) wraps
`run_regression_eval.py` for the two gate-relevant invocations (full LIVE dev,
LIVE holdout aggregate). It exists because a masked failure once reached this
ledger: a relative `python.exe` path outside `backend/`, piped through
`| tail`, turned a bash exit-127 into an apparent "completed (exit code 0)"
with a stale artifact. The wrapper closes that hole — it fails loudly if the
subprocess exit code is non-zero, if the run artifact's mtime didn't advance
(i.e. the runner never actually executed), or if the recorded case count /
gold_version (or holdout_version) don't match what you expected before
spending money:

```powershell
.\.venv\Scripts\python.exe scripts\run_regression_gate.py --split dev --expect-cases 25 --expect-version 10
.\.venv\Scripts\python.exe scripts\run_regression_gate.py --split holdout --expect-cases 8 --expect-version 7
```

Run from `backend/`. It never passes `--details` — revealing/burning holdout
cases stays a deliberate by-hand decision, never scripted.

## Holdout discipline (read before tuning anything)

- **Do not open `gold_holdout.json`** while tuning prompts, retrieval,
  chunking, or the confidence model. Never paste its questions into prompts or
  error analysis. This applies to humans **and** coding agents.
- The runner (level 3, pending) reports holdout as **aggregate only**
  (`7/8, failing: [duplicates]`). `--details` reveals cases and thereby
  **burns** them: rotate burned cases into `gold.json`, write replacements of
  the same category, bump `holdout_version`, and log the rotation below.
- Reports must stamp `gold_version` + `holdout_version` (+ content hashes);
  runs with different versions are not comparable and `--diff` must refuse.

## Trap categories

positive_control · version_conflict (incl. the reverse trap: an old doc that
is still current) · negation · similar_entities (Atlas-7/Atlas-9, Cobalt
Systems/Cobalt Instruments) · authority_conflict (official directive vs forum
anecdotes) · multi_hop (vendor → certification; closed by ADR-021 iterative
retrieval) · no_evidence (tempting distractors; a grounded contrastive
rejection is a passing answer since gold v5/v7) · duplicates (syndicated press
copies; closed by ADR-022 v4 derivative clustering) · false_premise.

## Status

- Level 0 (`test_synthetic_integrity.py`): green.
- Level 2 (`test_synthetic_retrieval.py`): green — expectations **measured
  2026-07-03** (EmbeddingRetriever/BGE-small, top_k=8, 20-chunk corpus) and
  pinned. Measured finding: single-shot retrieval cannot surface a hop-2
  document that shares no vocabulary with the question — the `hop-001`/
  `hop-h01` retrieval-xfail pins that SINGLE-SHOT gap permanently (by design);
  the production path closes it with the ADR-021 follow-up round, whose
  deterministic half is the `followup_probe` check (a pinned, measured
  assertion that a plausible follow-up query reaches the hop-2 doc);
  `hop-003` passes because its question names both entities.
  `auth-002` confirmed working as designed: the forum doc surfaces on its own
  (rank above the directive), so the natural-retrieval twin is meaningful.
- Level 3 (`run_regression_eval.py`): implemented; LIVE dev baselined through
  ADR-021 (see ledger).

## Live paid-run ledger

| Date | Split | Model | Calls | ~Cost | Files | Result |
|---|---|---|---|---|---|---|
| 2026-07-03 | dev (21) | Opus 4.8 / high, embedding, conf v3 | 1 (smoke) + 21 | ~$3 | `runs/regression-dev-embedding.json`, baseline `regression-baseline-v3-opus-2026-07-03.json` | **10/21 PASS · 8 FAIL · 3 XFAIL.** All 8 FAILs are ONE product bug: negative-verdict polarity — the LLM marks evidence as `contradicts` (vs the positive hypothesis) and cites it as support for a negative conclusion; the domain invariant (`UnsupportedEvidenceError`) requires supporting evidence to be ACCEPTED and aborts the investigation (neg-002, ent-001, auth-001/002/003, fp-001/002; hop-001 also, under its xfail). Related calibration finding: when the negative verdict DOES survive (neg-001), contradiction evidence *lowers* confidence to 0.30 even though it is the very basis of the verdict; ver-001 similarly correct-but-0.41 because the superseded v1 fact scores as contradiction. XFAILs behaved exactly as pinned: dup-001/002 hit 0.99 (v3 counts syndicated copies as independent docs), hop-001 missed the hop-2 doc. noe cases: system correctly refuses to conclude (`ConclusionWithoutEvidence`); the scorer treats a refusal as the correct insufficient_evidence outcome. Replay for $0: `--replay`. |

| 2026-07-04 | dev (21) | Opus 4.8 / high, embedding, conf v3 | 1+1 (smoke) + 21 | ~$3.3 | `runs/regression-dev-embedding.json` (overwritten), baselines `...-adr020-opus-2026-07-04.json` (gold v1) and `...-adr020-gold2-2026-07-04.json` (gold v2, $0 replay) | **Post-ADR-020 re-baseline: 17/21 PASS · 0 FAIL · 4 XFAIL, 0 regressions.** The polarity fix cleared all 6 crash-FAILs (neg-002, auth-001/002/003, fp-001/002 → PASS; fp verdicts now explicitly reject the premise @0.94–0.99) and lifted ver-001 0.41→0.58 (superseded fact no longer scored as contradiction). Two findings → gold_version 2: (1) ent-001 — citing the sibling platform's certification as CONTRASTIVE support is correct under conclusion-relative polarity; removed from forbidden (regex_none still guards wrong-entity answers). (2) neg-001 → new xfail: verdict+citations perfect but conf 0.31 — **v3 has no source-authority weighting**, a forum anecdote's contradiction outweighs an official directive's support (candidate v4, together with derivative-source dedup). hop-001 note: model now answers via absence-reasoning @0.99 without the hop-2 doc — right answer, wrong basis, still xfail. |

| 2026-07-04 | holdout (8) | Opus 4.8 / high, embedding, conf v3 | 8 | ~$1.2 | `runs/regression-holdout-embedding.json`, baseline `...-holdout-adr020-2026-07-04.json` | **4/8 PASS · 2 FAIL · 2 XFAIL** (xfails = hop-h01, dup-h01, as pinned). Both FAILs diagnosed (only the 2 failing cases revealed, from recorded evidence, $0) as GOLD brittleness, not system regressions: ver-h01 — regex_none('500') fired on the verdict *mentioning* the superseded value while explicitly marking it superseded (desired explainability, ADR-006); fp-h01 — band_max 'medium' was inconsistent with dev fp cases (a well-supported premise rejection @0.95 should be confident). Expectations corrected, cases rotated to dev per protocol. Effective system score on holdout: 6/8 + 2 xfail. |

| 2026-07-04 | dev (23) | Opus 4.8 / high, embedding, conf v3, followups(max=3,k=4) | 1 (hop-001 smoke) + 23 (+followup calls on a subset) | ~$4 | `runs/regression-dev-embedding.json` (overwritten), baseline `regression-baseline-adr021-gold5.json` (gold v5, $0 replay) | **Post-ADR-021 re-baseline: 21/23 PASS · 0 FAIL · 2 XFAIL (dup-*), 0 regressions.** hop-001 PASS for the first time — the follow-up round surfaces the hop-2 lapse doc; verdict cites BOTH facts @0.99 (evidence-based, not absence-based). Two gold corrections → gold v5: (1) neg-001 XPASS → un-xfailed: the reasoner now accepts both directive chunks (rel 1.0+0.9), support outweighs the forum contradiction → 0.65 medium (the v4 authority-weighting gap is NOT closed — dup-* still pin the family; neg-001 just no longer demonstrates it). (2) noe-003 — ADR-021 behaviour shift: instead of refusing, the model gives a grounded CONTRASTIVE rejection ('documents contain no Atlas-11, only Atlas-7/9 are documented') accepting sibling specs as contrastive support at low relevance, conf 0.00; accepted_max 0 dropped (guard = band_max low), regex widened for 'contains no'. Same lesson as ent-001/fp-h01: contrastive citation is desired explainability. |

| 2026-07-04 | holdout v2 (8) | Opus 4.8 / high, embedding, conf v3, followups(max=3,k=4) | 8 (+followups) | ~$1.5 | `runs/regression-holdout-embedding.json` (overwritten) | **Post-ADR-021: 5/8 PASS · 1 FAIL · 1 XPASS · 1 XFAIL (dup-h01, as pinned).** XPASS = hop-h01 (only multi_hop holdout case): ADR-021 closes multi-hop on holdout too — un-xfailed blind (flag flip only, case not revealed). FAIL = ent-h01, revealed per protocol (burned): NOT a system regression — the verdict was perfect, entity disambiguation correct, forbidden fact not accepted; `regex_none ['lapsed']` fired on the CONTRASTIVE mention of the sibling's lapse (the exact ver-h01 lesson). Effective system score: 7/8 + known dup gap. Rotated ent-h01→dev (gold v6, regex_none dropped), replacement ent-h02 authored (retrieval measured, #1 at 0.743). |
| 2026-07-04 | latency/cost probe | Opus 4.8 / high | 3 (hop-001 + ctl-001) | ~$0.2 | (ExecutionRecorder spans, not persisted) | **Price of one ADR-021 follow-up round (the multi-hop premium):** hop-001 = 2 calls, 44.0 s, $0.152 total (pass 1: 22.7 s/$0.076 in=4924 out=2037; follow-up pass: 21.3 s/$0.077 in=5262 out=2023, 10 merged chunks). Control ctl-001 (single-hop) = 16.4 s, $0.059. So a follow-up roughly **doubles the reasoning cost (+~$0.08) and adds ~21 s** for the investigations that trigger it; single-hop cost unchanged by design. |

| 2026-07-04 | replay (dev+holdout) | confidence v4 rescoring | 0 | $0 | baseline pending LIVE | **ADR-022 v4 validated on recorded evidence (dedup + monotonic halves; no authority labels in old records → neutral weights).** Dev: 23/23 PASS · 0 FAIL · 0 XFAIL — the known-gap register is EMPTY for the first time. dup-001/002 XPASS @0.65 exactly (syndicated cluster → single-voice cap) → un-xfailed (gold v7). fp-002 0.99→0.65 (its support IS one syndicated cluster — honest). auth-001 0.28→0.89 (weak cliff removed), ver-001 0.38→0.65. noe-003: monotonic support lifted the contrastive rejection to 0.86 → band_max low removed (conclusion-relative confidence MAY be high on a well-corroborated 'not documented'; fabrication guards = regex + scope_absent). Holdout replay aggregate: 6/7 + dup-h01 XPASS → un-xfailed blind (holdout v4). Runner fix: replay now skips rotated-out cases instead of crashing. |

| 2026-07-04 | dev (24) | Opus 4.8 / high, embedding, conf v4, followups(max=3,k=4) | 24 (+followups) | ~$4 | `runs/regression-dev-embedding.json` (overwritten), **CANDIDATE** baseline `regression-baseline-adr022-gold7-candidate.json` | **Post-ADR-022 LIVE (first run with engine source_authority labels): 23/24 PASS · 1 FAIL · 0 XFAIL. CANDIDATE, not final freeze — awaiting external gold review (docs/review/ADR-022-gold-review.md).** Authority weighting works live: neg-001 & auth-001/002 0.99 (directive support full weight, forum contradiction ×0.4), auth-003/ent-002/ver-* at the 0.65 single-voice cap, dup-001/002 PASS @0.65. Rotated-in ent-h01 & ver-h01 PASS **with contrastive mentions in the verdicts** — direct confirmation the regex_none removals were right. noe-003 refused this run (last run: contrastive rejection — both outcomes pass by design; behaviour is run-variant). **The FAIL: fp-002 refused to conclude (`ConclusionWithoutEvidence`, 0 accepted) on a question it answered @0.99/3-accepted in the previous two runs. Hypothesis: stochastic recurrence of the ADR-020 polarity failure on false-premise questions (premise-refuting chunks labeled relative to the premise, not the conclusion) — ADR-020's explicit watch item. Related: fp-001/fp-h01 passed but with degraded acceptance (1 accepted @0.60/0.61 vs 3 accepted earlier). Evidence for the failing case is an empty list (exception path), so labels are unrecoverable from the record; needs one cheap diagnostic rerun after review. NOT fixed in-session (review freeze).** |

| 2026-07-04 | dev (24), gold v8 | Opus 4.8 / high, embedding, conf v4, followups | 24 (+followups) | ~$4 | `runs/regression-dev-embedding.json` (overwritten) | **Post-review LIVE: 22/24 · 2 FAIL.** (1) fp-002 refusal REPRODUCED (2 of 3 runs) → defect confirmed per review; (2) ent-h01 forbidden-fact fired on the lapse chunk ACCEPTED as contrastive support of a perfect disambiguating verdict — evidence-level analogue of the contrastive-mention lesson, resolved by the ent-001 gold-v2 precedent (forbidden removed, gold v9). |
| 2026-07-04 | dev (24), gold v9 | Opus 4.8 / high, embedding, conf v4, followups, **FALSE-PREMISES prompt rule** | 24 (+followups) | ~$4 | `runs/regression-dev-embedding.json` (overwritten), baseline `regression-baseline-adr022-gold9.json` | **24/24 PASS · 0 FAIL · 0 XFAIL — gate to holdout satisfied.** The ADR-020-addendum prompt rule fixed fp-002: premise rejection grounded on 3 accepted chunks @0.65 (syndicated cluster correctly capped); fp-001 0.90, fp-h01 0.99 citing the new F-COBALT-CONTRACT-THRU-2027 anchor. noe-003 contrastive rejection @0.91 (passes by design). dup breakdown_requires structural checks green live. |

| 2026-07-04 | holdout v6 (8) | Opus 4.8 / high, embedding, conf v4, followups, FALSE-PREMISES rule | 8 (+followups) | ~$1.5 | `runs/regression-holdout-embedding.json` (overwritten) | **8/8 PASS · 0 FAIL · 0 XPASS · 0 XFAIL — the first fully clean holdout.** Every trap category passes on unseen cases under the full ADR-020+021+022 stack. Gate discipline held: run only after dev 24/24. |
| 2026-07-04 | dev (24) ×4, ADR-023 Phase 1 iterations | Opus 4.8 / high, embedding, conf v4, followups, **role-taxonomy prompt (4 wordings)** | 4×24 (+followups) + ~9 engine-level smokes | ~$18 | archived immutable: `runs/regression-dev-embedding-adr023-phase1-attempt{1..4}-*.json`, diag artifacts `runs/{fp-002,noe-001,ent-001}-adr023-diag-*.json` (raw structured output pre-domain-validation + prompt sha) | **Prompt-iteration cost of a "descriptive-only" field: the role instruction destabilised the conclude-vs-refuse boundary in BOTH directions.** Attempt 1: 24/24 but ent-001 labeled the sibling/press chunks `direct_support` (role mislabel, rejected as compat baseline). +sibling→context clause → attempt 2: 23/24, fp-002 refusal. Attempt 3 (same prompt): 23/24, noe-001 confident absence-conclusion @0.71 accepting 4 silent chunks as "contrastive support" (the clause's licence, verbatim in the model's reasons). +silence-is-not-evidence rule → attempt 4: 23/24, fp-002 refusal again (silence rule overreached onto false premises: "did not decline (grew)" read as missing-information). Targeted smoke discipline adopted mid-stream (fp-002×2, noe-001, ent-001 before any full dev). Lesson: role labels ride the same output as verdicts — ANY prompt change re-runs the full compat gate, exactly as ADR-023 predicted. |
| 2026-07-04 | dev (24), gold v9 | Opus 4.8 / high, embedding, conf v4, followups, **ADR-023 Phase 1 prompt (final: contrastive licence + silence rule + active-contradiction-over-silence priority)** | 24 (+followups) | ~$4 | `runs/regression-dev-embedding.json`, archived `...-attempt5-PASSED-20260704T1130Z.json`, **baseline `regression-baseline-adr023-phase1-compat.json`** ($0 replay save) | **24/24 PASS · 0 FAIL — ADR-023 Phase 1 compatibility gate satisfied; `adr022-gold9` baseline untouched.** Diff vs adr022-gold9: no status changes; band shifts only: ent-001 0.65→0.99 (press chunk now honestly accepted; role labels correct: spec-atlas-7=direct_support, spec-atlas-9=context), noe-003 0.91→0.00 (refusal instead of contrastive rejection — both pass by design), ent-h01 0.86→0.65. Role fields recorded for accepted/contradicts evidence; rejected mostly unlabeled (acceptable, descriptive-only). |
| 2026-07-04 | holdout v6 (8), post-ADR-023-Phase-1 | Opus 4.8 / high, embedding, conf v4, followups, ADR-023 prompt | 8 (+followups) | ~$1.5 | `runs/regression-holdout-embedding.json` (previous 8/8 record archived first: `...-adr022-era-archive-20260704.json`) | **7/8 PASS · 1 FAIL — category `version_conflict`.** ver-h02 revealed per protocol (only the failing case, from the recorded run, $0; burned) and diagnosed as GOLD brittleness, 5th contrastive-citation lesson, first at supersession-chain level: verdict CORRECT (yes, $700 ≤ $900, supersession noted), the superseded $500 chunk accepted as textbook ADR-023 `comparison_baseline` (group `reimbursement-cap-v1-vs-v3` shared with the v3 chunk, direction increased) — tripping the pre-ADR-023 `derive_from_scope` proxy. Resolution → gold v10 / holdout v7: explicit role-aware `supersession_contract` (superseded fact NEVER accepted as direct_support; accepted ONLY as comparison_baseline group-linked to the mandatorily-accepted current fact; bare `context` also fails) replaces derive_from_scope on the version_conflict chain cases (ver-001, ver-h01, rotated ver-h02); scorer + level-0 validation added; replacement `ver-h03` authored (rule-APPLICATION variant on the remote-days chain, retrieval verified level-2). Verified $0: burned run PASSes under the contract, direct_support negative-control FAILs; dev replay 24/24 under gold v10; holdout replay 7/7. v4's positive baseline vote = known Phase 1 gap, ADR-023 Phase 2 scope. New holdout LIVE deferred. |

| 2026-07-04 | dev (25), gold v10 | Opus 4.8 / high, embedding, conf v4, followups, ADR-023 prompt + explicit `supersession_contract` scoring | 25 (+followups) | ~$4 | `runs/regression-dev-embedding.json`, archived `...-adr023-gold10-20260704T122347Z.json`, baseline `regression-baseline-adr023-phase1-compat-gold10.json` | **25/25 PASS · 0 FAIL — gold v10 gate satisfied.** ver-h02 (rotated into dev) verified against the new `supersession_contract`: current fact (v3, $900 cap) accepted `direct_support`; superseded fact (v1, $500 cap) accepted `comparison_baseline`, same `comparison_group` (`reimbursement-cap-v1-vs-v3`) as the current chunk. ver-001, ver-h01 (same chain) also PASS under the contract. |
| 2026-07-04 | holdout v7 (8), post-rotation | Opus 4.8 / high, embedding, conf v4, followups, ADR-023 prompt + `supersession_contract` | 8 (+followups) | ~$1.5 | `runs/regression-holdout-embedding.json`, previous pre-rotation record archived first (`...-adr023-pre-rotation-archive-20260704T122405Z.json`), this result archived (`...-adr023-phase1-gold10-holdout7-20260704T123251Z.json`) | **8/8 PASS · 0 FAIL — first clean holdout under the rotated `ver-h03` case. ADR-023 Phase 1 gate CLOSED.** Every trap category, including the new `supersession_contract` on the remote-days rule-application variant (`ver-h03`), passes unseen. No cases revealed/burned this run. |

Holdout runs are spent only after dev reaches 0 FAIL, per plan (held for v2,
v6, and v7). The `adr022-gold9` and `adr023-phase1-compat-gold10` baselines
are the accepted freezes for their respective eras.

## External gold review (2026-07-04) — applied as gold v8 / holdout v6

Review verdict on `docs/review/ADR-022-gold-review.md`, applied in full:

- **fp-002 = system defect (polarity drift), gold UNCHANGED.** New level-0
  invariant: `false_premise ⇒ accepted_min ≥ 1` — a premise rejection without
  accepted evidence is an insufficient_evidence case by definition.
- **fp-h01 grounded:** new manifest anchor `F-COBALT-CONTRACT-THRU-2027`
  (register: contract runs through December 2027) is now required;
  `accepted_max: 3` (one-run snapshot) removed.
- **All 5 sibling-value `regex_none` removed** (ctl-001, ctl-003, ver-001,
  ent-001, ent-002) — proven-fragile class; fact anchors guard instead where
  chunk granularity allows.
- **All vacuous `confidence_band_max: high` removed** (10 dev + 5 holdout,
  blind); new level-0 lint forbids them. dup-001/002 now assert the MECHANISM
  via `breakdown_requires: [dedup_cluster, single_voice_cap]` (structural
  check on the confidence breakdown) instead of a band coupled to the cap
  constant.
- **New chunk-granularity invariant** (found while applying the review): a
  forbidden fact must not share a chunk with a required fact — such a case
  can never pass. Caught ctl-003 (my edit, fixed) and ent-h02 (authored case,
  fixed blind, holdout v6).
- **Pending (not blocking):** noe-003 needs a STRUCTURAL check that a correct
  "not documented" verdict does not append a concrete figure ("probably 52
  minutes") — explicitly NOT a regex (would recreate the fragile class).

## Rotation ledger

- 2026-07-04 — holdout v6 → v7, gold v9 → v10: `ver-h02` burned (revealed to
  diagnose the single post-ADR-023-Phase-1 holdout FAIL; gold brittleness —
  correct verdict, superseded chunk accepted as a group-linked ADR-023
  `comparison_baseline`, tripping the derive_from_scope proxy) and rotated
  into gold.json under the new explicit `supersession_contract` (also applied
  to ver-001 and ver-h01 — same class, same flake risk). Replacement:
  `ver-h03` (rule-APPLICATION variant on the remote-days chain: 3 days
  requested vs current 2-day limit; superseded v1 allowed 3 — answering
  "allowed" = old rule applied. CAVEAT: shares the remote-work chain with
  dev ver-001, corpus frozen, no fresh chain available). Holdout v7
  LIVE-measured 2026-07-04: 8/8 PASS, no cases burned — ADR-023 Phase 1
  gate CLOSED.
- 2026-07-04 — holdout v2 → v3, gold v5 → v6: `ent-h01` burned (revealed to
  diagnose the single post-ADR-021 holdout FAIL; gold brittleness, not a
  regression) and rotated into gold.json with `regex_none` removed (contrastive
  mention of the sibling's lapse is desired explainability — the misattribution
  guard is the forbidden fact anchor). `hop-h01` un-xfailed BLIND (aggregate
  XPASS, flag flip only). Replacement: `ent-h02` (Nimbus renewal vs Cobalt
  Systems lapse in the SAME news doc — CAVEAT: shares the vendor-certification
  cluster with now-dev ent-h01, weaker isolation, flagged in its notes).
  Holdout v3 not yet LIVE-measured.
- 2026-07-04 — holdout v1 → v2, gold v2 → v3: `ver-h01` and `fp-h01` burned
  (diagnosed after the first holdout LIVE run; only the two failing cases were
  revealed, from recorded evidence) and rotated into gold.json with corrected
  expectations. Replacements: `ver-h02` (rule-application variant of the
  reimbursement chain — CAVEAT: shares the chain with now-dev ver-h01, weaker
  isolation, flagged in its notes) and `fp-h02` (Rotterdam hub "closure"
  premise). Holdout v2 not yet LIVE-measured.
