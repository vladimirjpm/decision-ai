# Pipeline Overview — Question to Verdict, and How We Check Ourselves

Source of truth for a future visual explainer page. Keep this updated as the
pipeline changes; the diagram shown in chat was generated from this content
and can be regenerated the same way.

---

## 1. Online path (every real request)

```
Вопрос ──▶ RAG: Retrieval ──▶ LLM Reasoning ──▶ Confidence v4 ──▶ Investigation
 (POST      (embed → top-k      (accept/reject     (dedup,          (Conclusion +
 /investi-   chunks + one        evidence,          authority        Evidence,
 gations)    bounded follow-up   verdict draft)      weighting,       branches via
             round if needed)                        monotonic        challenges)
                                                       support)
```

| Stage | What happens | Key files |
|---|---|---|
| Вопрос | Free-text question normalized into a `DecisionSpec` | `api/routes.py`, `domain/decision_spec.py` |
| RAG: Retrieval | `EmbeddingRetriever` (BGE-small, local ONNX) embeds the question, brute-force cosine over precomputed chunk vectors, returns top-k; `DECISIONAI_RETRIEVAL_FOLLOWUP_QUERIES_MAX` allows one bounded follow-up round for multi-hop questions | `infrastructure/retrieval/embedding_retriever.py`, ADR-017, ADR-021 |
| LLM Reasoning | `LlmReasoningEngine` judges each retrieved chunk as evidence (accepted / contradicts / rejected) relative to the conclusion (not the positive hypothesis — ADR-020), drafts a verdict; also labels `role` / `comparison_group` / `comparison_direction` (ADR-023, descriptive only) | `infrastructure/reasoning/llm.py`, ADR-020, ADR-023 |
| Confidence v4 | Deterministic scoring: derivative-source dedup (syndicated copies → one voice), source-authority weighting (official policy > forum post), monotonic support (no artificial "weak" cliff) | `domain/confidence_model.py`, ADR-018, ADR-022 |
| Investigation | Immutable aggregate: `Conclusion` + `EvidenceItem[]`; challenges create new immutable branches, never mutate the root | `domain/investigation.py`, ADR-004, ADR-005 |

**Always logged**, regardless of outcome:
- `retrieval_traces` — what was retrieved and why (ADR-017)
- Evidence provenance — `document_id` / `page` / `chunk_id` / `hypothesis_id` on every `EvidenceItem` (migration 0008)
- `ExecutionRecord` — operational span tree, the 4th explainability pillar (ADR-010)
- Raw evidence snapshot — every real LLM run's evidence is saved to `backend/tests/eval/synthetic/runs/regression-<split>-<retriever>.json` (only in the eval harness, not prod requests — see below)

---

## 2. Offline path (comparison / regression — manual, not automatic)

This is a **separate cycle**, run by hand, against a **synthetic fictional
corpus** (Meridian Dynamics) with hand-authored expected answers. It exists so
that changing the embedding model, prompt, LLM, or confidence formula can be
checked mechanically instead of by vibes.

```
gold.json / gold_holdout.json ──▶ run_regression_eval.py ──▶ Baseline + Ledger ──▶ /lab UI
 (expected verdict, required/       (replays saved evidence      (regression-       (dev 25/25,
  forbidden facts, confidence       against gold, scores          baseline-*.json,  holdout 8/8
  bands, structural checks)         PASS/FAIL/XFAIL/XPASS)         README ledger)    dashboard)
```

| Term | Meaning |
|---|---|
| **LIVE** | A real run against the actual LLM + retriever. Costs money. Saves evidence to `runs/regression-<split>-<retriever>.json` (dev) or the holdout equivalent. |
| **`--replay`** | Re-scores the SAME saved evidence against (possibly updated) gold expectations or confidence logic. $0, no API calls. Use this after any scoring-only change. |
| **dev split** | 25 cases (`gold.json`), tunable — you're allowed to look at these, iterate prompts against them. |
| **holdout split** | 8 cases (`gold_holdout.json`), one per trap category. **Never read these while tuning.** Revealing a holdout case ("`--details`") **burns** it — it must then be rotated into dev and replaced. |
| **Baseline** | A named, frozen snapshot of a scored run (`regression-baseline-<tag>.json`) — never overwritten, used for future `--diff` comparisons. |
| **Gate wrapper** | `scripts/run_regression_gate.py` — wraps a LIVE gate run so a masked failure (wrong exit code, stale file, wrong gold version) can't quietly pass. See below. |
| **`/lab` UI** | Read-only dashboard showing the latest dev/holdout results and per-case drill-down (currently missing per-check detail — known gap, see memory `project-regression-lab-checks-persistence`). |

### Trap categories (what the synthetic corpus is designed to catch)
`positive_control`, `version_conflict` (superseded facts), `negation`,
`similar_entities` (Atlas-7 vs Atlas-9), `authority_conflict` (directive vs
forum anecdote), `multi_hop`, `no_evidence`, `duplicates` (syndicated press),
`false_premise`.

### Why the gate wrapper exists
A LIVE dev run once appeared to "complete successfully" but never actually
executed — a relative `python.exe` path outside `backend/`, piped through
`| tail`, turned a bash exit-127 into an apparent "exit code 0" with a stale
artifact left over from a previous run. `run_regression_gate.py` closes this:
it checks the runner's real exit code (no pipe swallowing it), confirms the
run artifact's file-modified-time actually advanced, and asserts the recorded
case count + `gold_version`/`holdout_version` match what was expected before
money was spent.

---

## 3. Status snapshot (update this section as things close out)

| Milestone | State | Result |
|---|---|---|
| ADR-019–022 (retrieval, polarity, iterative retrieval, confidence v4) | ✅ closed 2026-07-04 | dev 24/24, holdout 8/8, baseline `adr022-gold9` |
| ADR-023 Phase 1 (evidence role taxonomy, descriptive-only) | ✅ closed 2026-07-04 | dev 25/25 (gold v10), holdout 8/8 (v7), baseline `adr023-phase1-compat-gold10` |
| ADR-023 Phase 2 (role as scoring input — group votes as one argument) | not started | needs its own ADR + explicit goal before work begins |

---

## 4. One-paragraph plain-language summary (for the visual page)

*A user asks a question. The system searches its documents for relevant
passages, has an LLM decide which passages actually support or contradict an
answer, and computes a confidence score from that evidence — weighting for
source authority, removing duplicate voices, and never penalizing strong
support with an artificial floor. Every step is logged: what was retrieved,
what the LLM decided about each piece of evidence, and how the confidence
number was built, so any answer can be traced back to its sources. Separately,
and only by hand, we replay those logs against a small test corpus with known
correct answers to check that a change (a new prompt, a new model, a new
scoring formula) didn't break anything — comparing before/after and keeping a
permanent, timestamped record of every such check.*
