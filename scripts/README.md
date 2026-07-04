# Dev scripts

Self-serve start/stop for the local dev stack (Postgres, backend, frontend) —
so you don't need to ask Claude to run it. All scripts are idempotent: safe
to re-run, they kill any stale listener on their port first (see the
zombie-socket note in the root `CLAUDE.md`).

| Script | What it does |
|---|---|
| `dev-start.ps1` | docker start decisionai-verify → alembic upgrade head → uvicorn :8000 → vite :5174 |
| `dev-stop.ps1` | Kills backend (:8000) and frontend (:5174). Leaves Postgres running. |
| `dev-status.ps1` | Prints JSON status (docker/backend/frontend up or down). |
| `dev-control.ps1` | Opens a browser page (`dev-control/`) with Start/Stop buttons + live status, instead of the command line. Calls the scripts above — same logic, just a UI on top. |
| `dev-common.ps1` | Shared helpers (`Stop-PortOwner`, `Test-PortOpen`); dot-sourced by the others, not run directly. |

Logs from `dev-start.ps1` land in `.dev-logs/` at the repo root (gitignored).

Usage from the repo root:

```powershell
.\scripts\dev-start.ps1     # or: .\scripts\dev-control.ps1  for the browser version
.\scripts\dev-stop.ps1
```
