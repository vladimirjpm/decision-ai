# DecisionAI

Decision Intelligence Layer — makes AI reasoning transparent, inspectable and
challengeable. See [docs/Vision.md](docs/Vision.md) for the why and
[docs/DemoV1-WalkingSkeleton.md](docs/DemoV1-WalkingSkeleton.md) for what the
first walking-skeleton milestone built.

> **Start here:** [docs/ProductDifferentiation.md](docs/ProductDifferentiation.md)
> — the load-bearing product decision. DecisionAI is an operating system for
> decision-making; confidence is one output, not the product. The moat is
> traceability, branching/challenge, explainability, reproducibility,
> auditability and operational cost — not the confidence formula.

> **For agents/day-to-day dev work, [CLAUDE.md](CLAUDE.md) is the authoritative,
> kept-current map** (ports, routes, migrations, ADR index, roadmap status).
> This README is the human-facing quick start; CLAUDE.md is denser and updated
> every time a route or migration changes.

## Status

Phases 1–6 core are done (walking skeleton → confidence model → branching →
workspace UI → decision normalization → real LLM reasoning with semantic
retrieval → the ADR-019–022 controlled regression corpus, milestone 2026-07-04:
dev 24/24, unseen holdout 8/8). See CLAUDE.md's "Roadmap phase status" table for
the live picture and [docs/Roadmap.md](docs/Roadmap.md) for the fuller narrative.

The original walking-skeleton wow-path still holds: **run investigation → see
rejected evidence → challenge it → branch → side-by-side compare** (confidence
drops 0.82 → 0.61, original preserved). The reasoning engine and retriever are
both swappable behind ports (`ReasoningEngine`, `Retriever`) — a real LLM
(`claude-opus-4-8`) and a semantic `EmbeddingRetriever` are wired in today via
`.env`, no domain/application edits.

## Layout

```
backend/
  app/
    domain/          # pure aggregate + value objects (ADR-001/004/005), no deps
    application/     # use-cases + ports (ReasoningEngine, InvestigationRepository)
    infrastructure/  # PostgreSQL (primary), scripted engine, seed catalog
    api/             # FastAPI routes, schemas, DI
  migrations/        # Alembic (real relational schema)
  tests/             # domain/application tests (in-memory repo, no DB)
frontend/            # React + TypeScript (Vite)
```

## Run it

Self-serve (no manual steps): `.\scripts\dev-start.ps1`, or `.\scripts\dev-control.ps1`
for a browser Start/Stop panel — see [scripts/README.md](scripts/README.md). Both
handle Postgres, migrations, backend and frontend, and are safe to re-run.

Manual version (Windows; adapt paths for `bin/activate` etc. on *nix):

```powershell
# 1. Postgres — a named container on :5544 (not the default 5432)
docker start decisionai-verify   # first time: docker run --name decisionai-verify -p 5544:5432 ...

# 2. Backend: install + migrate + serve (must run from backend/ — .env is read relative to CWD)
cd backend
python -m venv .venv && .\.venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe app.main:app --port 8000   # no --reload: leaves zombie sockets on Windows

# 3. Frontend, separate terminal
cd frontend
npm install
npm run dev -- --port 5174 --strictPort
```

Backend: http://localhost:8000 (docs at `/docs`) · Frontend: http://localhost:5174

## Tests

```bash
cd backend
pytest tests --ignore=tests/eval   # unit/integration; fast, $0
```

The tests exercise the full create → challenge → compare path through the real
domain and application layers using the in-memory repository (no database
needed). `tests/eval/` is separate — decision-correctness evals, some of which
hit a live LLM and cost money; see [`backend/tests/eval/README.md`](backend/tests/eval/README.md)
before running those.

## Endpoints

The walking-skeleton core:

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/investigations` | Run an investigation, persist it |
| GET  | `/api/investigations/{id}` | Fetch an investigation |
| POST | `/api/investigations/{id}/challenge` | Include rejected evidence → new branch |
| GET  | `/api/investigations/{branch_id}/comparison` | Side-by-side vs parent |

Plus normalization, PDF ingestion, the tree view, and two read-only reporting
slices (`/api/eval-runs*` for paraphrase reproducibility, `/api/regression-lab*`
for the ADR-019–022 milestone) — see CLAUDE.md's "API routes" table for the
full, current list.
