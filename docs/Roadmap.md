# Roadmap

**Working style:** vertical slices toward a usable demo, not horizontal
completion of one layer at a time. "Real today" means it runs through the real
domain + PostgreSQL; the ReasoningEngine is still a deterministic **scripted**
stub (swappable behind a port — see [Architecture](Architecture.md), ADR-006).

---

## Phase 1 — Decision Engine v1  ✅ done

Deterministic engine, scripted ReasoningEngine, real domain + Postgres, tested.

- [x] Include Evidence (challenge a set-aside source → branch)
- [x] Exclude Evidence (remove a source the AI used → branch)
- [x] Confidence Model v1 (deterministic, explainable; see [ConfidenceModel.md](ConfidenceModel.md))
- [x] Branch creation (immutable original, ADR-004/005)

Every visible challenge yields a distinct, meaningful decision change
(include E3/E5, exclude E2/E4) — no dead no-op branches.

---

## Phase 2 — Evaluation Harness (Decision Benchmark)  ✅ MVP done

**Goal:** a ground-truth spec + regression safety, so the engine can be trusted
and later measured. Engine-agnostic by design (DI) — the same dataset will
measure a real LLM engine in Phase 5. Against the scripted engine it is partly
self-checking; full payoff lands with real reasoning.

Lives in `backend/benchmark/`; run with `python -m benchmark`.

- [x] Test dataset of documents (evidence sources)
- [x] Real business questions (`benchmark/dataset/scenarios.json`)
- [x] Expected evidence (ground truth per scenario)
- [x] Expected contradictions
- [x] Batch runner (engine injected; in-memory repo)
- [x] JSON / HTML report
- [x] Regression tests (baseline diff + `tests/test_benchmark.py`)

- [x] Confidence calibration (Brier + reliability bins + ECE; `benchmark/calibration.py`)
- [x] `confidence_model_version` persisted (scores are attributable; migration 0004)

Depth grows later: more questions/documents, more challenge types, larger labeled
dataset (calibration is indicative at N=5), and LLM-vs-baseline comparison once
Phase 5 lands. See [ADR-009](ADR/ADR-009-integration-and-evaluation-against-reality.md).

---

## Phase 3 — Decision Diff  ✅ done

Real route `/case/:caseId/diff/:branchId` (not a modal); React Router introduced.

- [x] Compare original vs branch (API: `/investigations/{branchId}/comparison`)
- [x] Confidence delta (big before→after gauge + badge)
- [x] Evidence delta (git-style changelist: verdict changes + newly supporting)
- [x] "Why changed" synthesis
- [x] Decision Diff as a real route/screen (promoted from modal)

---

## Phase 4 — Investigation Workspace  ✅ done

- [x] Investigation tree data (API: `/investigations/{rootId}/tree`)
- [x] Investigation Tree (left-rail UI) — рекурсивное дерево, confidence + Δpp на узлах
- [x] Branch navigation — маршрут `/case/:caseId/branch/:branchId`, workspace для любой ветки
- [x] Challenge pipeline — Include (rejected) + Exclude (accepted/contradicts), оба типа в UI
- [x] Workspace layout — verdict hero, evidence board, branch banner, diff → open branch workspace
- [x] Decision Diff → "Open branch workspace →" кнопка закрывает разрыв в пользовательском пути

MVP simplification: Case = root investigation (no Case aggregate, no migration).

---

## Phase 4.5 — Decision Normalization  ✅ done

**Goal:** уменьшить разброс из-за разных формулировок одного вопроса, зафиксировать
предмет расследования до запуска и сделать workflow тестируемым по устойчивости.

- [x] Порт `DecisionNormalizer` + `ScriptedDecisionNormalizer`
- [x] Enum `DecisionType` (закрытый, 7 значений + OTHER)
- [x] Статический dict `DIMENSIONS_BY_TYPE` (детерминированные criteria)
- [x] Provenance на каждом поле (`user_stated` / `ai_suggested` / `template`)
- [x] `canonicalKey` — ключ идентичности для дедупликации и группировки
- [x] Проекция confirmedSpec → `InvestigationQuestion` (домен не тронут)
- [x] `POST /normalize` API endpoint
- [x] LandingPage: два шага (textarea → spec review с provenance бейджами → Confirm & Run)
- [ ] Differences-gate (LLM-era: задаём вопрос при неоднозначном `businessGoal`)
- [ ] `NormalizationRun` persistence (write-once store, post-MVP)
- [ ] Paraphrase-кластеры и type-consistency-rate в Phase-2 harness

Vector similarity search — пост-MVP; в MVP шаблоны по типу захардкожены.

See [ADR-014](ADR/ADR-014-decision-normalization.md).

---

## Phase 5 — Intelligent Evidence Reasoning  ✅ done (pending live verification)

**Goal:** one vertical slice — PDF in, verdict with a traceable reason out — replacing the
scripted stub behind the existing `ReasoningEngine` port. See [ADR-017](ADR/ADR-017-intelligent-evidence-reasoning.md).
Ordered so each step consumes the previous; shipped as one phase, not split across two.

- [x] Minimal ingestion: `document_id`, `page`, `chunk boundary`, `text`
- [x] Minimal retrieval trace: candidates, top-K, scores, strategy version
- [x] `LlmReasoningEngine` — real `ReasoningEngine` port implementation (Opus 4.8, adaptive
      thinking, structured output), consumes retrieval
- [x] Evidence accept/reject + reason + linked hypothesis + confidence impact
- [x] Multi-document verdict + full trace — retrieval wired into `CreateInvestigation` /
      `ChallengeInvestigation`, `RetrievalTrace` keyed by investigation/branch id
- [ ] *Extensions (post-MVP, inside this phase):* entities/dates/tags/quality/summary,
      ingestion versioning, versioned retrieval config, reranking, metadata filtering

**Verified offline** (37 tests, no API key needed) **and live** (2026-07-01, real Anthropic
key + 7-PDF Long-COVID corpus, 603 chunks, Opus 4.8). End-to-end `POST /api/investigations`
produces evidence-grounded verdicts with per-source confidence breakdown, multi-document
synthesis, and `contradicts` verdicts that lower confidence. Two calibration weaknesses
surfaced (single-document over-counting inflates to the 0.99 cap; the −0.2 WEAK_PENALTY on
sub-threshold accepted sources) — logged in [OpenQuestions.md](OpenQuestions.md), not blocking.
Retrieval is still the `LexicalRetriever` placeholder (keyword-only, language-blind — queries
must be English); real quality needs embeddings, a Phase 5 extension.

---

## Phase 6 — Decision Evaluation & Regression Lab  ✅ core done — MILESTONE 2026-07-04

**Goal:** measure and surface verdict consistency across paraphrases of the same
decision, closing the category's core trust risk (see [ADR-016](ADR/ADR-016-decision-regression-lab.md)).
Depends on Phase 5 — on the scripted engine every paraphrase collapses to the same
hardcoded spec, so the suite has no real signal to show.

Headless foundation + evidence base done (2026-07-02): 3 live paraphrase-variance cases on
the embeddings corpus (`factual_reliable_symptoms`, `calibration_variants`,
`vaccine_effectiveness`), corpus-controlled before/afters, v3 calibration confirmed honest
across stable/thin/single-source corpus conditions. Details: ADR-016 Update 2026-07-02 and
[`backend/tests/eval/README.md`](../backend/tests/eval/README.md) ledger. Read-only
Reproducibility Report (`/reproducibility/:caseId`) already ships this on existing data.

**Separately, the ADR-019–022 controlled regression corpus** (correctness against a
gold-labeled synthetic corpus, not paraphrase consistency) reached its own milestone
2026-07-04: dev 24/24, unseen holdout 8/8, accepted baseline `adr022-gold9`. Its read-only
milestone showcase shipped the same day at `/lab` (dev case table + drill-down, holdout as
an aggregate only — `gold_holdout.json` is never opened). See ADR-016's 2026-07-04 update for
why this is a related-but-distinct feature from the paraphrase lab below.

**Still remaining — this ADR's own `TestSuite`/`SuiteRun` diff-UI:**

- [ ] `TestSuite` / `SuiteRun` data model (computed projection, ADR-002 pattern)
- [ ] Metrics: verdict class match, confidence deviation, evidence overlap, rejected↔accepted
      transition without explanation (via Phase 5 retrieval trace), latency/cost
- [ ] Diff view for divergent runs (reuses `DecisionDiffPage`)
- [ ] Pass/warning/fail status per suite run

---

## External access for third-party testing (idea, not scheduled)

**Question that prompted this (2026-07-04):** could an external team (e.g. a
peer 6 months into their own corporate-decision-AI product) test *their own*
PDFs through our reasoning/confidence pipeline, without us building anything
new? Conclusion reached:

- **Already possible today, zero new code:** `POST /documents` (PDF upload) +
  `POST /investigations` (ask a question) already implement "their documents,
  our decision" end to end — ingestion → embedding retrieval → LLM reasoning
  → confidence v4 → full Investigation. The gap is only *delivery*: someone
  has to physically call the API (curl/Postman) against a reachable server —
  there's no self-serve UI or auth yet, and everything currently only runs on
  localhost.
- **If they don't want to upload real documents to us at all** (any reason —
  privacy, confidentiality): three options ranked by effort —
  1. Test with anonymized/synthetic sample docs (0 work, weakest proof).
  2. **Self-host** (their infra, their API key, data never leaves their
     machine) — needs a `docker-compose` package (Postgres + backend +
     frontend) + a setup doc; nothing architectural, pure packaging. Not
     built yet.
  3. Ephemeral "process and discard" mode — `ingest_pdf` currently always
     persists to Postgres permanently; there is **no delete endpoint at
     all**. Adding either `DELETE /documents/{id}` or a no-persist code path
     is a small, real scope item, not just config.
- **API-key access (programmatic, no UI)** is a separate, smaller ask than
  "don't send us data at all" — it only removes the "someone has to click a
  button" friction, it does **not** address data-residency concerns (their
  files still land in our Postgres). Needed if pursued:
  - API-key auth dependency (small — one FastAPI check).
  - **Tenant/namespace isolation** so their documents don't mix into the same
    retrieval pool as our own test/eval corpus — currently `Document` /
    `Investigation` have no owner field at all; needs a migration + an
    `owner_id` filter added to every retrieval query. This is the one
    non-trivial piece if this path is taken.
  - HTTPS / a reachable deployment (assumed handled by whoever stands up
    production).

**Not decided/scheduled — deliberately left open** until there's an actual
counterpart who wants to test and states which constraint (privacy vs.
convenience vs. "just show me a demo") actually applies to them.

## Deferred (decided, not scheduled)

- **Monthly landscape monitoring** — recurring scan of new papers/products in RAG
  evaluation, provenance, cross-query consistency (RAGAS/TruLens/Foundry/CQC-RAG line),
  digest into `docs/landscape/`. Agreed 2026-07-02, deliberately not set up yet.

## Architecture direction (not yet scheduled)

Fixed as direction, not built — pulled in when the phases above reach them:

- Confidence Model v2 — weighted explainable factors ([ADR-007](ADR/ADR-007-confidence-model-v2.md))
- Analyzer pipeline — extensibility for future agents, e.g. data-correctness ([ADR-008](ADR/ADR-008-analyzer-pipeline.md))
- Real Case aggregate + multi-angle investigations
- Decision Graph view (ADR-002), arbitrary branch-to-branch diff

See [OpenQuestions.md](OpenQuestions.md).
