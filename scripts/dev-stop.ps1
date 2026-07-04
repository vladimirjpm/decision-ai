# Stops DecisionAI's backend (:8000) and frontend (:5174). Leaves the
# Postgres container running — stop it separately with:
#   docker stop decisionai-verify
# (left running on purpose: restarting Postgres is slower and rarely needed
# just to restart the app servers).

$ErrorActionPreference = "SilentlyContinue"
. "$PSScriptRoot\dev-common.ps1"

Write-Host "Stopping backend (:8000)..."
Stop-PortOwner -Port 8000

Write-Host "Stopping frontend (:5174)..."
Stop-PortOwner -Port 5174

Write-Host "Done."
