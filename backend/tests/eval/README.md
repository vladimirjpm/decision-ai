# DecisionAI evaluation suite (ADR-009 / ADR-016)

Checks that investigations come out **correct in shape** and that **retrieval
finds the right documents** — kept deliberately separate from the model's
unpredictability. One spec file drives everything: [`eval_spec.yaml`](eval_spec.yaml).

**Adding an eval = add a block to `eval_spec.yaml`. No new test code.**

## The three levels

| Level | What it protects | Determinism | Where | Cost |
|---|---|---|---|---|
| **1 — structure** | Output contract: conclusion present, confidence ∈ [0,1], breakdown non-empty, evidence provenance (`document_id/page/chunk_id/hypothesis_id`) survives the aggregate → **repository round-trip** → **API projection** | Deterministic (fake reasoner) | `test_structure.py` | free, CI |
| **2 — retrieval** | The right documents surface in top-k for a question; retrieved chunks are well-formed | Deterministic (EmbeddingRetriever, BGE-small ONNX — offline after 1st model download) | `test_retrieval.py` | free, CI |
| **3 — semantic** | Does the AI actually get it right: verdict mentions the expected concept, confidence lands in the right band, synthesis spans ≥N documents | **Non-deterministic** (real Opus) | `run_semantic_eval.py` | needs API key + $, **manual, not CI** |

Why the split: an LLM's verdict text and exact confidence vary run to run, so
levels 1-2 never assert on them — they assert the *contract* and *retrieval*, which
must stay stable. Level 3 asserts only tolerant, band/keyword-shaped properties.

Level 1 is what would have caught the provenance bug (2026-07-01): the engine
produced the fields, but the DB mapping dropped them and the schema never exposed
them. `require_provenance` checks all three layers.

## The spec

Each case carries per-level expectations; each level reads only its own block:

```yaml
- id: multidoc_respiratory
  question: "What are the most common respiratory symptoms of Long COVID?"
  kind: multi_document
  retrieval:                              # level 2
    must_include_documents: [ijerph-19-16010, nihpp-2021]
    min_distinct_documents: 2
  structure:                             # level 1
    min_evidence: 3
    require_provenance: true
  semantic:                              # level 3 (manual)
    verdict_contains_any: [dyspnea, cough, breath, respiratory]
    min_distinct_documents: 2
```

Retrieval expectations were **measured** against this corpus (semantic
EmbeddingRetriever, `top_k: 8`), not guessed — re-measured 2026-07-02 when
embeddings replaced the lexical placeholder.

## Corpus

A subset of the loaded COVID papers, **copied into [`corpus/`](corpus)** so the
suite is self-contained and CI-safe (no dependency on `data-sources-pdf/`):

- `nihpp-2021.pdf` — post-acute effects meta-analysis (the "five most common
  effects: fatigue 58% …" source) → strong factual verdict
- `ijerph-19-16010.pdf` — pooled symptom estimates, incl. variant breakdowns →
  multi-document + confidence calibration
- `pone-0281884.pdf` — "Living with long COVID" systematic review → multi-document

Tradeoff: ~5 MB of PDFs live in the repo so CI is reliable. To swap the corpus,
replace the files and update the `corpus:` block.

## The 3 questions

1. **`factual_reliable_symptoms`** — strong factual verdict (fatigue et al.)
2. **`multidoc_respiratory`** — must synthesise across ≥2 documents
3. **`calibration_variants`** — confidence differentiation; canonical
   single-document over-counting case (ADR-018) — watched at level 3, not asserted
   deterministically

## Run

```powershell
# from backend/  (levels 1-2, deterministic, no key)
.\.venv\Scripts\python.exe -m pytest tests/eval -q

# level 3: real LLM, needs ANTHROPIC_API_KEY, prints a report (manual, not CI)
.\.venv\Scripts\python.exe tests/eval/run_semantic_eval.py
.\.venv\Scripts\python.exe tests/eval/run_semantic_eval.py --case multidoc_respiratory

# paraphrase variance — LIVE (real calls) then REPLAY (free, no calls)
.\.venv\Scripts\python.exe tests/eval/run_semantic_eval.py --paraphrase-variance calibration_variants
.\.venv\Scripts\python.exe tests/eval/run_semantic_eval.py --replay calibration_variants
```

Level-3 output is a report, not a gate: exit code = number of cases with a failed
check. First run (2026-07-01, Opus 4.8): factual → fatigue @0.99 ✓, respiratory →
dyspnea/cough across 2 docs @0.99 ✓, variants → 0.93 confidence but evidence from
**one** document (the single-document over-counting ADR-018 watches for).

### Record / replay — pay once, iterate the confidence model for free

Confidence is a **pure function of evidence**; only producing the evidence costs an
LLM call. So a LIVE `--paraphrase-variance` run **auto-saves** each run's evidence to
`runs/variance-<case>.json`, and `--replay <case>` recomputes v2/v3 (and any future
model) from that file **with zero API calls**. Every run's first line logs its
**MODE** — `LIVE` (real calls, costs money) or `REPLAY` (from disk, $0) — and the
mode + timestamp + model are stored in the JSON.

Workflow: run LIVE once per question set → then tune the confidence model and
re-check before/after via REPLAY as many times as you like for free. Only spend a
new LIVE call when you add a new question or suspect retrieval/LLM behaviour drifted.
The saved `runs/*.json` are committed so the paid baseline is shared, not re-paid.

Files are **tagged by retriever** so a before/after keeps both: lexical keeps the
historic `variance-<case>.json`; embedding runs land in
`variance-<case>-embedding.json`. Override per run with
`--retriever {lexical|embedding}`; cap phrasings with `--limit N` to bound cost.

## Live paid-run ledger (what real money bought — read before spending more)

Every entry below is a **real, billed LLM run** whose evidence is committed to
`runs/` and re-derivable for **$0** via `--replay`. Check here before launching a
new LIVE run — the answer may already be on disk.

All 2026-07-02 runs are Opus 4.8 / high on the current **6-PDF corpus** (6 phrasings
each unless noted), so they form corpus-controlled before/afters. The 2026-07-01
rows used a **stale 3-PDF corpus** and have been overwritten by the 07-02 lexical runs.

| Date | Case | Retriever | Calls | ~Cost | File | Key finding |
|---|---|---|---|---|---|---|
| 07-02 | `factual_reliable_symptoms` | **embedding** | 6 | ~$0.5–1 | `variance-factual_reliable_symptoms-embedding.json` | **After.** spread **0.00** (all 0.99), 4–7 ev / 2–4 docs. |
| 07-02 | `factual_reliable_symptoms` | **lexical** | 6 | ~$0.5–1 | `variance-factual_reliable_symptoms.json` | **Before.** spread **0.42** (0.57–0.99); p3 → 1 doc / 0.57. |
| 07-02 | `calibration_variants` | **embedding** | 6 | ~$0.5–1 | `variance-calibration_variants-embedding.json` | spread v2 **0.55** / v3 0.31; high-band v2 4/6→v3 **0/6**; ijerph-dominant. |
| 07-02 | `calibration_variants` | **lexical** | 6 | ~$0.5–1 | `variance-calibration_variants.json` | spread v2 **0.24** / v3 0.33; high-band 6/6→v3 **1/6**; ijerph-dominant. |
| 07-02 | `vaccine_effectiveness` | **embedding** | 1 (1st, unsaved) + 1 (backfill) | ~$0.15+$0.15 | `variance-vaccine_effectiveness-embedding.json` | Verdict correct (0.77 then 0.93, high), PASS both times. v3 caps 1/1→0/1 (genuinely single-source: one vaccine paper). Recall win: lexical returned 0–1 vaccine chunks. |

### What the money bought — the asymmetry IS the finding

The corpus-controlled before/afters give an **honest, non-cherry-picked** result — and
the asymmetry is what makes it credible (a retriever that "always wins" is suspect):

- **Well-supported question (`factual`)** → embeddings **collapse** confidence spread
  **0.42 → 0.00**. Clean win. This is the ADR-016 thesis proven: paraphrase-driven
  confidence instability came from **retrieval churn, not the confidence model**.
- **Under-powered question (`calibration_variants`)** → embeddings do **NOT** reduce
  spread (v2 even rose 0.24 → 0.55). Correct behaviour: the corpus has ~one variant-
  specific source (ijerph). Embeddings honestly surface when a paraphrase drifts to
  what the corpus can't answer (p4 pulled 4 docs, LLM found them non-specific →
  confidence fell to 0.44), instead of lexical's rigid token-lock uniformity. **v3's
  single-source cap fires for BOTH** (high-band collapses 4/6→0/6 and 6/6→1/6) — live
  confirmation that the cap catches single-dominant support regardless of retriever.
- **Recall (`vaccine_effectiveness`)** → embeddings surface the vaccine paper lexical
  missed; correct verdict, high confidence (0.77, then 0.93 on the backfill run) both
  times. Recall win confirmed live (offline it was 0–1 chunks). **v3 caps it too**
  (1/1→0/1 high-band) — the corpus genuinely has only one vaccine paper, so the cap
  firing here is correct, same pattern as `calibration_variants`, not a fluke.

**Takeaway:** embeddings + v3 give *honest* calibration. Embeddings stabilise confidence
where the corpus genuinely supports the question and fix recall for off-vocabulary
questions; they do **not** manufacture stability where the corpus is thin — and v3 caps
single-source confidence in that case. Neither pretends the corpus can answer what it
can't. Honest caveat that holds throughout: chunk-level / exact doc-set churn is not
lower under embeddings (they draw from a wider set) — the win is confidence calibration
+ recall + support depth, not "the same chunks every time".
Replay any saved run for free: `python tests/eval/run_semantic_eval.py --replay <case> --retriever <r>`.

### Bug found and fixed: the API was silently serving stale lexical data (2026-07-02)

Once a case had **two** saved files (`variance-<case>.json` for lexical,
`variance-<case>-embedding.json` for embedding), `GET /api/eval-runs` globbed both,
keyed a dict by `case_id` in filesystem-sort order, and let the later entry win.
`-embedding.json` sorts **before** the plain `.json` alphabetically (`-` < `.`), so
lexical silently overwrote embedding in the dict — the landing page's "paid" badges
and the Reproducibility Report were showing the **stale lexical numbers** even though
production runs on `DECISIONAI_RETRIEVER=embedding`. Money was spent to prove the
embedding result; the UI was quietly showing the old one.

Fixed: both `GET /api/eval-runs` and `GET /api/eval-runs/{case_id}` now explicitly
prefer the embedding-tagged file when both exist (matching the production default),
and both responses carry a `retriever` field so the UI/API consumer can see which
run backs the numbers. Verified live in the browser after the fix: the
`calibration_variants` report now shows the embedding run's `4/6→0/6` high-band
collapse and `0.55→0.31` spread, not lexical's `6/6→1/6` / `0.24→0.33`.

**Second gap found the same session:** `vaccine_effectiveness` was paid for (RUN E,
below) but `--case` mode never called `_save_variance` — evidence only reached
stdout, never disk, so the UI showed "no runs yet" for a theme real money was spent
on. Fixed: `_run_case` now accepts `save: bool`, persisting a one-run `runs: []`
report in the same shape `--paraphrase-variance` writes. Guarded to only fire on an
explicit single-case run (`save=bool(args.case)`) — the full-suite loop (no `--case`)
must never overwrite a multi-run paraphrase-variance file with a 1-run save. Re-ran
`--case vaccine_effectiveness --retriever embedding` (~$0.15) to backfill the badge;
confirmed live in the browser: "1 runs · paid". Bonus finding from the recomputed
report: v3 caps `vaccine_effectiveness` too (1/1→0/1 high-band, v2 0.93→v3 capped) —
consistent with the corpus reality (only one vaccine paper, genuinely single-source).
