# DecisionAI — Navigation Map for Claude

Decision Intelligence Platform: transparent, verifiable, challengeable AI investigation of
business decisions. **Read this file before touching any code.**

---

## How to start the project

Self-serve: `.\scripts\dev-start.ps1` / `dev-stop.ps1`, or `.\scripts\dev-control.ps1` for a browser Start/Stop panel (see `scripts/README.md`). Manual version:

```powershell
docker start decisionai-verify              # Postgres on :5544 (NOT :5432 — taken by swimm-postgres)
cd backend
.\.venv\Scripts\alembic.exe upgrade head   # always safe to run
.\.venv\Scripts\uvicorn.exe app.main:app --port 8000        # no --reload: leaves zombie sockets on Windows
# separate terminal:
cd frontend && npm run dev -- --port 5174 --strictPort      # → http://localhost:5174 (5173 taken by Swimm)
```

**Critical:** uvicorn must be started from `backend/` — Pydantic Settings reads `.env` relative
to CWD. Wrong directory → wrong port → 500.

---

## Ports

| Service | Address | Container |
|---|---|---|
| PostgreSQL | `localhost:5544` | `decisionai-verify` |
| Backend API | `http://localhost:8000` | — |
| Frontend | `http://localhost:5174` | — |

---

## Architecture — 4 layers (DDD, strict dependency rule)

```
frontend/src/          React + TypeScript SPA
backend/app/
  api/                 FastAPI routes, schemas, deps  ← framework lives here only
  application/         Use-cases, ports (Protocols), telemetry, comparison, tree
  domain/              Pure Python: Investigation, EvidenceItem, Conclusion,
                       DecisionSpec, ConfidenceModel — zero framework imports
  infrastructure/      DB repos (SQLAlchemy), reasoning engines, pricing, seed
```

Dependency rule: `domain` ← `application` ← `infrastructure`/`api`; domain knows no FastAPI, SQLAlchemy, or HTTP.

---

## Key domain concepts

| Concept | File | Notes |
|---|---|---|
| `Investigation` aggregate | `domain/investigation.py` | Immutable after creation (ADR-004) |
| `EvidenceItem` / `Conclusion` | `domain/investigation.py` | verdict: accepted / contradicts / rejected; conclusion confidence float 0–1 |
| `DecisionSpec` | `domain/decision_spec.py` | Normalized form of a question; `DecisionType` enum |
| `ConfidenceModel v2/v3/v4` | `domain/confidence_model.py` | Deterministic, versioned; selected via `DECISIONAI_CONFIDENCE_MODEL_VERSION`, old runs keep their stored version. v4 (ADR-022, default): v3's doc-grouping + cap, plus derivative-source dedup (excerpt containment), authority weighting (engine-labeled), monotonic support (no weak cliff) |
| `ExecutionRecord` | `application/telemetry.py` | Operational span tree (ADR-010) |

---

## Port pattern (swappable implementations)

```
application/ports.py          ReasoningEngine, DecisionNormalizer, Retriever, Embedder Protocols
infrastructure/reasoning/
  scripted_engine.py          Current stub (hardcoded AI-regulation scenario)
  scripted_normalizer.py      Current stub (always returns risk_analysis spec)
infrastructure/retrieval/
  lexical_retriever.py        TF-cosine placeholder ($0, keyword-only, language-blind)
  embedding_retriever.py      Semantic cosine (DEFAULT) — fixes ADR-016 recall blocker
infrastructure/embedding/
  fastembed_embedder.py       Local ONNX BGE-small (Embedder port); $0, offline after 1st download
```

Switch to LLM: implement the Protocol, set `DECISIONAI_REASONING_ENGINE=llm` in `.env`.
Retriever is selected by `DECISIONAI_RETRIEVER` (`embedding` default | `lexical`); chunk
vectors are precomputed at ingest into `chunks.embedding` (migration 0009), brute-forced in
numpy at query time. NB: `fastembed_embedder.py` installs a stub `PIL` before importing
fastembed — this host's Application Control policy blocks Pillow's DLL, which fastembed only
needs for image embeddings (we use text). Backfill pre-existing chunks:
`.\.venv\Scripts\python.exe scripts\backfill_embeddings.py`.

---

## API routes  (`api/routes.py`)

| Method | Path | What it does |
|---|---|---|
| GET | `/api/config` | Runtime mode: `reasoning_engine`, `live`, `llm_model`, confidence version, `retriever` (UI badge) |
| GET | `/api/eval-runs` | Summaries of recorded paraphrase-variance runs (count, model, paid?) |
| GET | `/api/eval-runs/{case_id}` | Full v2/v3 breakdown per paraphrase — recomputed from saved evidence, $0 |
| POST | `/api/normalize` | Free-text → `DecisionSpec` (via `DecisionNormalizer`) |
| POST | `/api/investigations` | Create investigation (accepts `{question}` body); 422 if no evidence found |
| GET | `/api/investigations/{id}` | Fetch investigation |
| GET | `/api/investigations/{id}/tree` | Branch tree for workspace sidebar |
| POST | `/api/investigations/{id}/challenges` | Add challenge → new branch |
| GET | `/api/investigations/{id}/diff/{branch_id}` | Diff between root and branch |
| GET | `/api/regression-lab/summary`, `/regression-lab/cases/{id}` | Read-only ADR-019–022 milestone showcase for `/lab` (dev baseline + holdout aggregate, drill-down); reads recorded JSON, never gold files, never LLM |
---
## Frontend routes  (`frontend/src/App.tsx`)

| Path | Page | Notes |
|---|---|---|
| `/` | `LandingPage` | Textarea → investigate; mode badge; per-theme example questions + run badges |
| `/lab` | `RegressionLabPage` | ADR-019–022 milestone dashboard: dev 24/24 · holdout 8/8, case table + drill-down |
| `/reproducibility/:caseId` | `ReproducibilityPage` | v2/v3 breakdown of recorded paraphrase runs (ADR-016 read-only slice) |
| `/case/:caseId` | `WorkspacePage` | Root investigation workspace |
| `/case/:caseId/branch/:branchId` | `WorkspacePage` | Branch workspace |
| `/case/:caseId/diff/:branchId` | `DecisionDiffPage` | Side-by-side diff |

---

## Migrations  (`backend/migrations/versions/`)

| File | What it adds |
|---|---|
| 0001 | investigations, evidence, conclusions |
| 0002 | evidence relevance + rationale |
| 0003 | conclusion breakdown (per-signal scores) |
| 0004 | conclusion model version field |
| 0005 | investigation_telemetry (ADR-010) |
| 0006 | documents + chunks (PDF ingestion, ADR-017) |
| 0007 | retrieval_traces (ADR-017) |
| 0008 | evidence provenance: document_id/page/chunk_id/hypothesis_id (ADR-017) |
| 0009 | chunks.embedding (JSON vector) for semantic retrieval (ADR-017) |
| 0010 | evidence.source_authority — engine-proposed label for confidence v4 (ADR-022) |

Run `alembic upgrade head` from `backend/` after any `git pull`.

---

## ADR index  (`docs/ADR/`)

| ADR | Decision |
|---|---|
| 001 | Investigation as aggregate root |
| 002 | Decision graph as generated view (not stored) |
| 003 | Evidence references source, not content |
| 004 | Investigations are immutable after creation |
| 005 | Branching model for challenges |
| 006 | Explainability-first design |
| 007 | Confidence model v2 (neutral prior, deterministic) |
| 008 | Analyzer pipeline |
| 009 | Integration & evaluation against reality |
| 010 | ExecutionRecord / operational telemetry |
| 011 | Challenge taxonomy (Override vs Argued Re-evaluation) |
| 013 | Confidence presentation modes (Verdict / Balance / Percentage) |
| 014 | Decision Normalization — free-text → DecisionSpec |
| 015 | Decision Trace View (reserved — epistemic ≠ operational trace) |
| 016 | Decision Regression Lab — consistency across paraphrases (needs ADR-017) |
| 017 | Intelligent Evidence Reasoning — ingestion, retrieval trace, real LlmReasoningEngine + EmbeddingRetriever (semantic retrieval, 2026-07-02) |
| 018 | Confidence Model v3 — grouped-by-document support, diminishing returns, single-source cap (Implemented; default for new runs) |
| 019 | Controlled regression corpus — synthetic fictional-company corpus (`backend/tests/eval/synthetic/`), fact-anchor truth layer, scope+supersession chains, dev/holdout split (levels 0+2 in CI; level-3 runner; LIVE dev+holdout baselined 2026-07-04) |
| 020 | Verdict-relative evidence polarity — evidence verdicts judged against the conclusion, not the positive hypothesis (fixes negative/false-premise crashes; prompt-only, confidence formulas unchanged; validated live) |
| 021 | Reasoner-driven iterative retrieval — ONE bounded follow-up round (`followup_queries`); closes multi-hop, forbids confident absence-conclusions. `DECISIONAI_RETRIEVAL_FOLLOWUP_QUERIES_MAX` (0 = off). Cost: +~21s/+$0.08 per triggering run |
| 022 | Confidence v4 — derivative-source dedup (excerpt containment ≥0.9, union-find clusters = voices), source-authority weights (engine labels, domain table), monotonic support (WEAK_PENALTY removed, completes ADR-018 §1). Default for new runs |
| 023 | Evidence role taxonomy (Proposed) — epistemic `role` (`comparison_baseline` etc.) + `comparison_group`/`direction` orthogonal to verdict; Phase 1 descriptive-only (v4 untouched, UI shows role AND real scoring treatment from breakdown); Phase 2 (group votes as one argument) gated by ADR-019 corpus |
---
## File structure rules (AI legibility)

These rules exist because agents read files top-down with a ~150-line window and generalize
the rest from what they saw. Violating them costs tokens and causes mistakes.

- **Files under ~1 500 lines.** Anything longer is read partially; the tail is skipped.
- **Purpose + public interface in the first ~50 lines.** That's what the agent anchors on.
- **This CLAUDE.md stays under 200 lines.** Lines beyond that are truncated in context.
- **Folder names are part of the context.** A well-named directory tells the agent what's
  inside without reading it. Prefer `infrastructure/reasoning/` over `infra/r/`.
- **Exceptions go at the top.** If a file deviates from the project pattern, say so in the
  first 10 lines — sampling does not detect deviations.
- **Large directories get a per-domain grouping.** When a folder has 20+ files, the agent
  sees only the first ~40 entries. Group by domain prefix so the subset is representative.

---

## What NOT to do

- Do not add LLM calls to `domain/` — domain is pure Python, no side-effects
- Do not store `DecisionGraph` in DB — it is computed from the branch tree (ADR-002)
- Do not skip `alembic upgrade head` after schema changes
- Do not start uvicorn from the repo root

---

## Roadmap phase status

| Phase | Status | What it covers |
|---|---|---|
| 1 — Walking Skeleton | ✅ done | End-to-end: question → evidence → verdict |
| 2 — Confidence v2 | ✅ done | Neutral prior, breakdown, model versioning |
| 3 — Branching | ✅ done | Challenges, immutable branches, DB tree |
| 4 — Investigation Workspace | ✅ done | Tree UI, branch nav, exclude challenges, layout |
| 4.5 — Decision Normalization | ✅ done | ScriptedNormalizer, POST /normalize, two-step landing |
| 5 — Intelligent Evidence Reasoning | ✅ done | PDF ingestion → retrieval trace → LlmReasoningEngine + semantic EmbeddingRetriever (ADR-017); offline + live-verified |
| 6 — Decision Evaluation & Regression Lab | ✅ done | ADR-019–022 proven: dev 24/24, unseen holdout 8/8; polarity (+false-premise rule), iterative retrieval, confidence v4 validated live; accepted baseline `adr022-gold9`, all rechecks replay $0. Lab UI shipped 2026-07-04 at `/lab` (milestone showcase, read-only); `/reproducibility` remains the separate ADR-016 paraphrase-consistency slice |
