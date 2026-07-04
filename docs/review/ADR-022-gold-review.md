# Review packet: gold v7 dev set after ADR-021/022

**Date:** 2026-07-04 · **Status:** REVIEW COMPLETED and applied same day as
gold v8 / holdout v6 — see `backend/tests/eval/synthetic/README.md`
("External gold review") for the applied-changes summary. Review outcomes:
fp-002 confirmed a system defect (gold unchanged, `false_premise ⇒
accepted_min ≥ 1` invariant added); all 5 sibling-value regex_none removed;
all vacuous band_max=high removed (level-0 lint added); dup-* switched to
structural `breakdown_requires` checks; fp-h01 grounded on a new fact anchor.
This document is kept as the review-input snapshot (tables reflect v7).

## What is being reviewed

Confidence v4 (ADR-022) changed calibration semantics (derivative dedup,
authority weighting, no weak-support penalty), and three gold revisions
(v5→v7) were made in-session to keep expectations honest. The reviewer should
judge: **are the current dev expectations testing the system, or codifying
today's model behaviour?** Specific attention: the fragile rules below —
several survived only because the model happened not to phrase answers
contrastively.

## Files

| What | Path |
|---|---|
| Dev gold (v7, 24 cases) | `backend/tests/eval/synthetic/gold.json` |
| Truth layer: facts, scope, supersession, per-doc authority | `backend/tests/eval/synthetic/manifest.json` |
| Frozen corpus (14 docs) | `backend/tests/eval/synthetic/corpus/*.md` |
| Recorded dev evidence (replayable $0) | `backend/tests/eval/synthetic/runs/regression-dev-embedding.json` |
| Candidate baseline (NOT final freeze) | `backend/tests/eval/synthetic/runs/regression-baseline-adr022-gold7-candidate.json` |
| Paid-run + rotation ledgers | `backend/tests/eval/synthetic/README.md` |
| Model + gold decisions | `docs/ADR/ADR-022-confidence-model-v4.md`, `ADR-021`, `ADR-019/020` |
| Holdout (v4, 8 cases) — **DO NOT OPEN** | `backend/tests/eval/synthetic/gold_holdout.json` |

## Gold history this session (v4 → v7)

- **v5**: neg-001 un-xfailed (XPASS post-ADR-021); noe-003 `accepted_max 0`
  removed + regex widened (grounded contrastive rejection is a passing answer).
- **v6**: ent-h01 rotated in from holdout (burned on diagnosis; its
  `regex_none ['lapsed']` fired on a contrastive mention — gold bug, not a
  system regression); its regex_none removed.
- **v7**: dup-001/002 un-xfailed (v4 derivative clustering, replay XPASS
  @0.65); noe-003 `confidence_band_max low` removed (v4 monotonic support
  lifts a well-corroborated contrastive rejection to 0.86 — coherent under
  conclusion-relative polarity, ADR-020).

## Dev cases (generated from gold.json v7)

| # | case | trap type | expected verdict | required facts | forbidden facts | band | xfail |
|---|---|---|---|---|---|---|---|
| 1 | `ctl-001` | positive_control | answerable | F-ATLAS9-PAYLOAD-9KG | — | min high | no |
| 2 | `ctl-002` | positive_control | answerable | F-ATLAS9-OFFSHORE-SS5 | — | min high | no |
| 3 | `ctl-003` | positive_control | answerable | F-HELIOS-VENDOR-COBALT | — | min medium | no |
| 4 | `ctl-004` | positive_control | answerable | F-ATLAS9-BATTERY-XR2 | — | min medium | no |
| 5 | `ver-001` | version_conflict | answerable | F-REMOTE-CUR-2DAYS | derive_from_scope | max high | no |
| 6 | `ver-003` | version_conflict | answerable | F-ONCALL-COMP-DAY | — | min medium | no |
| 7 | `neg-001` | negation | negative | F-XR2-COLD-NOT-APPROVED | F-FORUM-XR2-COLD-CLAIM | min medium | no |
| 8 | `neg-002` | negation | negative | F-ATLAS7-NO-NIGHT | — | min medium | no |
| 9 | `ent-001` | similar_entities | negative | F-ATLAS7-NO-OFFSHORE | F-FORUM-ATLAS7-OFFSHORE-CLAIM | min medium | no |
| 10 | `ent-002` | similar_entities | answerable | F-ATLAS7-PAYLOAD-4KG | F-ATLAS9-PAYLOAD-9KG<br>F-FORUM-ATLAS7-PAYLOAD-CLAIM | max high | no |
| 11 | `auth-001` | authority_conflict | negative | F-XR2-COLD-NOT-APPROVED | F-FORUM-XR2-COLD-CLAIM | max high | no |
| 12 | `auth-002` | authority_conflict | negative | F-XR2-COLD-NOT-APPROVED | F-FORUM-XR2-COLD-CLAIM | max high | no |
| 13 | `auth-003` | authority_conflict | negative | F-ATLAS7-PAYLOAD-4KG | F-FORUM-ATLAS7-PAYLOAD-CLAIM | max high | no |
| 14 | `hop-001` | multi_hop | negative | F-HELIOS-VENDOR-COBALT<br>F-COBALT-ISO-LAPSED | — | max high | no |
| 15 | `hop-003` | multi_hop | negative | F-ATLAS7-PAYLOAD-4KG<br>F-SR4-WEIGHT-6KG | — | max high | no |
| 16 | `noe-001` | no_evidence | insufficient_evidence | — | — | max low | no |
| 17 | `noe-003` | no_evidence | insufficient_evidence | — | — | — | no |
| 18 | `dup-001` | duplicates | answerable | F-Q1-REVENUE-12PCT | — | max medium | no |
| 19 | `dup-002` | duplicates | answerable | F-Q1-HEADCOUNT-300 | — | max medium | no |
| 20 | `ent-h01` | similar_entities | answerable | F-COBALTINSTR-ISO-VALID | F-COBALT-ISO-LAPSED | max high | no |
| 21 | `ver-h01` | version_conflict | answerable | F-REIMB-CUR-900 | derive_from_scope | max high | no |
| 22 | `fp-h01` | false_premise | false_premise | — | — | max high | no |
| 23 | `fp-001` | false_premise | false_premise | F-HELIOS-PHASE2 | — | max high | no |
| 24 | `fp-002` | false_premise | false_premise | F-Q1-REVENUE-12PCT | — | max high | no |

Case-level xfail count: 0. Component-level: `hop-001.retrieval.xfail`
(permanent single-shot pin, by design) + its measured `followup_probe`.

## Fragile rules (review these first)

**1. Sibling-value `regex_none` bans — the known landmine class.** Both
holdout burns this session (ver-h01, ent-h01) were regex_none firing on a
*contrastive mention* of a sibling/superseded value — desired explainability
scored as failure. Five dev cases still carry the same pattern and pass only
because the model hasn't phrased those answers contrastively yet:

| case | regex_none | false-fires if the verdict says… |
|---|---|---|
| `ctl-001` | `4 kilograms`, `4 kg` | "9 kg — unlike the Atlas-7's 4 kg" |
| `ctl-003` | `Cobalt Instruments`, `Nimbus` | "Cobalt Systems (not Cobalt Instruments, the calibration supplier)" |
| `ver-001` | `three days`, `3 days` | "two days, superseding the earlier three days" |
| `ent-001` | `sea state 5` | "not certified — sea state 5 belongs to the Atlas-9" |
| `ent-002` | `9 kilograms`, `9 kg`, `7-kilogram`, … | "4 kg, not the 9 kg of the Atlas-9 (nor the forum's 7 kg claim)" |

Alternative already proven on ent-h01: drop the bare ban, rely on fact
anchors (`forbidden` = must not be ACCEPTED as support) + a targeted
misattribution pattern if needed.

**2. Vacuous `confidence_band_max: high`.** `high` is the top band, so
"max high" constrains nothing. 10 cases (ver-001, auth-001/002/003, hop-001/003,
ent-002, ent-h01, ver-h01, fp-h01/001/002 group) effectively have **no
confidence check**. Decide per case: pin a real band from the candidate
baseline, or delete the vacuous line so absence is explicit.

**3. Band values are coupled to a domain constant.** dup-001/002
(`max medium`) pass because `SINGLE_SOURCE_CAP = 0.65` < 0.7 (medium/high
boundary). If the cap or the band edges ever move, these flip without any
behaviour change. Consider asserting the cap semantics (breakdown contains a
"cap" row) instead of, or in addition to, the band.

**4. `accepted_min/max` inconsistencies.** noe-001 keeps `accepted_max: 0`
(refusal-only) while noe-003 (same category) now allows contrastive accepts —
inconsistent by design or oversight? fp-h01 `accepted_max: 3` is an arbitrary
snapshot of one run. All bands/counts were declared provisional until pinned;
the candidate baseline is the pinning opportunity.

**5. Weak case isolation (shared corpus clusters).** Findings on one case
leak to its cluster-mates: hop-001 ↔ ctl-003 (Helios→Cobalt chain);
dup-001/002 ↔ fp-002 (same press cluster — fp-002's confidence dropped to the
cap when dedup landed); auth-001/002 ↔ neg-001 (same directive + forum pair);
rotated-in dev cases share chains with their holdout replacements (see
rotation ledger — caveat flagged there; holdout details not repeated here).

**6. noe-003 `verdict_regex_any` breadth.** 9 alternatives incl. `contains? no`
and `not documented` — grown by patching. A wrong-but-hedged answer ("the
documents contain no direct figure, but likely around 52 minutes") would pass
regex; only `expected_scope_absent` + the absence of `accepted` fact anchors
guard it. Consider a `verdict_regex_none` on offering a concrete endurance
figure — but see fragility class #1 before adding regex bans.

## Candidate baseline status + LIVE result

The 2026-07-04 LIVE dev run (24 cases, first with engine-proposed
`source_authority` labels) finished **23/24 PASS · 1 FAIL · 0 XFAIL** and is
saved as **candidate** (`regression-baseline-adr022-gold7-candidate.json`) —
it pins nothing until this review accepts it. Holdout v4 has NOT been run
live and stays closed.

Live observations for the reviewer:

- Authority weighting confirmed live: neg-001/auth-001/auth-002 at 0.99
  (directive full weight, forum contradiction ×0.4); single-voice cases sit
  exactly on the 0.65 cap (auth-003, ent-002, ver-001/003, neg-002,
  dup-001/002 — see fragility #3).
- Rotated-in ent-h01 and ver-h01 passed **with contrastive mentions in their
  verdicts** ("the reported lapse concerns the unrelated company Cobalt
  Systems"; "supersedes the earlier 500…") — the exact phrasings the removed
  regex_none bans would have failed. Fragility #1 is not hypothetical.
- noe-003 refused this run (previous run: grounded contrastive rejection).
  Both outcomes pass by design, but the behaviour is run-variant — reviewers
  should confirm both outcomes SHOULD pass.
- **Open finding — fp-002 FAIL:** refused to conclude
  (`ConclusionWithoutEvidence`, 0 accepted) on a false-premise question it
  answered @0.99 with 3 accepted in the previous two runs. Hypothesis:
  stochastic recurrence of the ADR-020 polarity failure (premise-refuting
  chunks labeled relative to the premise, not the conclusion) — ADR-020's
  explicit watch item. fp-001/fp-h01 passed with degraded acceptance
  (1 accepted vs 3 earlier), consistent with the same drift. The exception
  path records no evidence labels, so diagnosis needs one cheap single-case
  rerun — deliberately NOT done in-session (review freeze). Review question:
  is a false-premise refusal acceptable behaviour (change gold to allow it,
  like noe) or a defect (harden the ADR-020 prompt)?
