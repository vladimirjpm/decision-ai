# Machine-readable status of the DecisionAI dev stack (JSON on stdout).
# Used by dev-control's web page; also fine to run by hand for a quick check.

$ErrorActionPreference = "SilentlyContinue"
. "$PSScriptRoot\dev-common.ps1"

$dockerRunning = $false
try {
    $state = docker inspect -f "{{.State.Running}}" decisionai-verify 2>$null
    $dockerRunning = ($state -and $state.Trim() -eq "true")
} catch {}

[ordered]@{
    docker   = $dockerRunning
    backend  = (Test-PortOpen -Port 8000)
    frontend = (Test-PortOpen -Port 5174)
} | ConvertTo-Json -Compress
