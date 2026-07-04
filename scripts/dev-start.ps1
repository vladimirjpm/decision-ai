# Starts DecisionAI's full dev stack: Postgres container, migrations,
# backend (uvicorn :8000), frontend (vite :5174). Safe to re-run — kills any
# stale listener on 8000/5174 first (see dev-common.ps1 / CLAUDE.md).
#
# Usage:  .\scripts\dev-start.ps1
# Stop:   .\scripts\dev-stop.ps1
# Logs:   .dev-logs\backend.log, .dev-logs\frontend.log (repo root)

$ErrorActionPreference = "Stop"
. "$PSScriptRoot\dev-common.ps1"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir = Join-Path $RepoRoot "frontend"
$LogDir = Join-Path $RepoRoot ".dev-logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

Write-Host "[1/4] Postgres (decisionai-verify, :5544)"
docker start decisionai-verify | Out-Null

Write-Host "[2/4] Migrations"
Push-Location $BackendDir
try {
    & ".\.venv\Scripts\alembic.exe" upgrade head
} finally {
    Pop-Location
}

Write-Host "[3/4] Backend (uvicorn :8000)"
Stop-PortOwner -Port 8000
Start-Process -FilePath (Join-Path $BackendDir ".venv\Scripts\uvicorn.exe") `
    -ArgumentList "app.main:app", "--port", "8000" `
    -WorkingDirectory $BackendDir `
    -RedirectStandardOutput (Join-Path $LogDir "backend.log") `
    -RedirectStandardError (Join-Path $LogDir "backend.err.log") `
    -WindowStyle Hidden

Write-Host "[4/4] Frontend (vite :5174)"
Stop-PortOwner -Port 5174
Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run", "dev", "--", "--port", "5174", "--strictPort" `
    -WorkingDirectory $FrontendDir `
    -RedirectStandardOutput (Join-Path $LogDir "frontend.log") `
    -RedirectStandardError (Join-Path $LogDir "frontend.err.log") `
    -WindowStyle Hidden

Start-Sleep -Seconds 2
Write-Host ""
Write-Host "Backend:  http://localhost:8000/api/config"
Write-Host "Frontend: http://localhost:5174/"
Write-Host "Logs:     $LogDir"
