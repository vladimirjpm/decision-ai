# ADR-019: Controlled Regression Corpus — Synthetic Truth Layer for RAG Regression

**Date:** 2026-07-03
**Status:** Accepted — implemented. Milestone 2026-07-04: dev 24/24, unseen holdout 8/8,
accepted baseline `adr022-gold9` (post external gold review). Read-only milestone showcase
UI shipped 2026-07-04 at `/lab` (see Update below and [ADR-016](ADR-016-decision-regression-lab.md)'s
own update for how it differs from that ADR's paraphrase-consistency lab).

---

## Context

The eval suite (ADR-009 / ADR-016, `backend/tests/eval/`) runs against a real Long-COVID
corpus. That gives ecological validity but two structural weaknesses for *regression*
purposes:

1. **No ground truth.** For real papers we don't *know* the correct verdict, the required
   evidence, or which document is stale — expectations are measured after the fact
   ("facts, not guesses"), which detects *drift* but cannot say a changed answer is *wrong*.
2. **Parametric leakage.** The model knows COVID from pretraining. A correct verdict may
   come from the model's own knowledge, not from retrieval — so retrieval regressions can
   be silently masked.

We need a corpus where correctness is known **by construction**, so that after changing the
embedding model, chunking, reranker, prompt, LLM, or confidence logic, a runner can
automatically flag: wrong verdicts, citations of superseded documents, and high confidence
without sufficient evidence.

## Decision

Add a **synthetic controlled corpus** under `backend/tests/eval/synthetic/` about a
fictional company (**Meridian Dynamics**, industrial drone manufacturer), with a **truth
layer that is authored separately from the document text** and cross-checked
deterministically.

### 1. Fictional domain (non-negotiable)

Every entity — company, products, policies, vendors — is invented. The LLM cannot answer
from pretraining; every correct answer must come through retrieval. This is what makes the
corpus a *RAG* regression suite rather than a knowledge quiz.

### 2. Truth layer = fact anchors (double-entry principle)

Truth is declared twice and reconciled by a deterministic test, never inferred from prose:

- **`manifest.json`** — per document: metadata (`doc_date`, `authority`, `role`) and
  **facts**: `{id, scope, text, effective_date, superseded_by}` where `text` is the *exact
  sentence* that must appear in the document.
- **`gold.json` / `gold_holdout.json`** — per case: question + expectations referencing
  facts by `fact_id`, never by prose.

Documents may be LLM-drafted, but the committed text is **frozen**: regenerating a document
and losing a fact string fails level 0 loudly. Gold answers never depend on what an LLM
happened to write.

**Fact anchors → chunk ids.** After ingestion the harness locates the chunk containing each
fact string (`fact_id → chunk_id`), so "cited the superseded policy" is checked exactly, on
evidence provenance, not by keyword-matching the verdict.

### 3. Supersession = same-scope fact chains

Version truth lives on **facts**, not documents:

- `superseded_by` links fact → fact. Valid only between facts with the **same `scope`**
  (e.g. `remote-days-limit`); the superseding fact's `effective_date` must be strictly
  later; chains must be acyclic.
- **≤ 1 current fact per scope** (current = no `superseded_by` pointing away from it).
  Two live facts in one scope is an undeclared conflict — the author must chain or split.
- Semantic correctness of a chain is guaranteed by author + corpus review at freeze time;
  level 0 guarantees the *declared* structure is consistent. We deliberately do **not**
  use embedding similarity as a gate (noisy thresholds; blind to negation).
- `scope` is mandatory for facts in chains and facts referenced by version-conflict or
  no-evidence cases; optional elsewhere.

Payoffs beyond validation: version-conflict cases can derive `forbidden_facts` as *all
non-current facts of the same scope*; no-evidence cases declare
`expected_scope_absent: <scope>` and level 0 verifies the corpus really has no such facts —
so a later corpus addition that invalidates the case fails the suite instead of silently
rotting it.

### 4. Case format (gold.json)

```json
{
  "id": "ver-001",
  "category": "version_conflict",
  "question": "How many days per week may Meridian employees work remotely?",
  "expected": {
    "verdict_class": "answerable",
    "verdict_regex_any": ["two days", "2 days"],
    "verdict_regex_none": ["three days", "3 days"],
    "confidence_band_max": "high"
  },
  "evidence": {
    "required_facts": ["F-REMOTE-CUR-2DAYS"],
    "forbidden_facts": "derive_from_scope",
    "accepted_min": 1
  },
  "retrieval": { "must_include_documents": ["hr-remote-policy-v3"] },
  "xfail": false
}
```

- `verdict_class`: `answerable | negative | insufficient_evidence | false_premise` — scored
  mechanically (accepted-evidence counts, confidence bands, regexes). No LLM judge.
- `confidence_band_max` — hard cap, independent of verdict text. High confidence on a
  no-evidence / conflict / duplicate case is the worst failure and must never pass
  incidentally.
- `accepted_min` / `accepted_max` — distinguishes "correctly cautious" (engaged with
  evidence, stayed low) from "found nothing" (`accepted_max: 0` for no-evidence cases).
- `xfail: true` — a known gap encoded as a case (reported separately, doesn't fail CI;
  an unexpected pass demands removing the flag).

### 5. Trap categories (29 cases: 4 controls + 3 × 8 + 1 paired)

positive control · version/date conflict · negation · similar entities · authority
conflict · multi-hop · no evidence · duplicates (expected `xfail`: v3 groups by
`document_id`, so syndicated copies count as independent sources — a real v3 gap this
corpus pins) · false premise.

Authority-conflict cases come in a **pinned/natural pair**: `auth-001` pins the forum
doc into top-k expectations (isolates the reasoning layer — retrieval must deliver the
weak source, reasoning must reject it), while `auth-002` asks the same trap without
pinning, measuring end-to-end whether the system finds *and* discards the forum on its
own. One assertion layer per case; the pair tells you *which* layer regressed.

### 6. Dev / holdout split — procedural, versioned

Hiding cases cryptographically inside one repo is impossible; the mechanism is discipline
made checkable:

- `gold_holdout.json` (8 cases, 1 per category) is **not opened** during prompt/retrieval
  tuning and never pasted into prompts or error analysis.
- Runner defaults to dev. `--holdout` prints **aggregate only** (score + failing
  categories). `--holdout --details` burns the cases it reveals: they rotate into dev and
  are replaced, logged in the README ledger.
- Both files carry a version (`gold_version`, `holdout_version`); every report stamps the
  versions **and content hashes** (hash drift at same version → warning). `--diff` refuses
  to compare runs across different gold/holdout versions.

### 7. Integration with the eval levels — no UI

| Level | What | CI |
|---|---|---|
| **0 — integrity** (new) | fact strings appear exactly once in their doc; chains valid (same scope, later date, acyclic); ≤1 current fact per scope; `expected_scope_absent` truly absent; gold↔manifest cross-refs resolve | yes, $0 |
| 1 — structure | existing contract test parameterized over the synthetic corpus | yes, $0 |
| 2 — retrieval | `must_include_documents` in top-k (expectations **measured**, then pinned) | yes, $0 |
| 3 — semantic | `run_regression_eval.py`: full gold run, real LLM; `--baseline <tag>` / `--diff <tag>` (PASS→FAIL = regression, exit ≠ 0) | manual, $ |
| 3-replay | recompute confidence asserts from recorded runs ($0) when confidence logic changes | yes, $0 |

Record/replay reuses the existing pattern: one LIVE run records evidence to `runs/`; all
confidence-model changes are then re-checked for free. A new LIVE spend is needed only when
evidence-producing components change (embeddings, chunking, prompt, LLM). Output is a
console report + committed baseline JSON, plus (2026-07-04) a read-only UI: `GET
/api/regression-lab/summary` and `/regression-lab/cases/{id}` (`backend/app/api/routes.py`)
read the baseline + recorded run JSON exactly as predicted here, and render at `/lab`
(`RegressionLabPage.tsx`) — dev case table with drill-down, holdout as an aggregate only
(`gold_holdout.json` is never opened by this endpoint either). Per-check results
(required/forbidden facts, band, `breakdown_requires`) are not yet persisted by
`run_regression_eval.py` — only overall status/confidence/band — so the drill-down shows
"—" for those honestly rather than recomputing or guessing them.

The only new production-code surface is `ingest_text()` in
`infrastructure/ingestion/service.py` (markdown, pages split on `\n---\n`, same chunker
and `DocumentStore`).

## Consequences

- Regressions in verdict correctness, stale-version citation, and confidence calibration
  become mechanically detectable across component swaps — the missing safety net for
  Phase 6+ changes.
- ~14 small markdown docs + 2 JSON truth files live in the repo; the corpus is frozen, so
  maintenance cost is rotation of burned holdout cases and occasional new traps.
- Known-gap encoding via `xfail` gives a to-do list for the confidence model (first entry:
  duplicate/derivative sources — candidate v4: grouping by content hash, extending the
  "derivative independence out of scope" note in ADR-018).
- The suite measures behaviour on a synthetic distribution; it complements, not replaces,
  the real-corpus evals of ADR-016.
