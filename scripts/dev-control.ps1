# Opens a local web page with Start/Stop buttons + live status for the whole
# dev stack — an alternative to running dev-start.ps1 / dev-stop.ps1 by hand.
# The page calls those exact same scripts, so there is one source of truth
# for the startup sequence.
#
# Usage: .\scripts\dev-control.ps1
# Safe to re-run: kills a previous control-panel process on its port first.

$ErrorActionPreference = "Stop"
. "$PSScriptRoot\dev-common.ps1"

$ControlPort = 5175
Stop-PortOwner -Port $ControlPort

$ServerJs = Join-Path $PSScriptRoot "dev-control\server.js"
Start-Process -FilePath "node" -ArgumentList "`"$ServerJs`"" -WindowStyle Hidden

Start-Sleep -Seconds 1
Start-Process "http://localhost:$ControlPort/"
Write-Host "Dev control panel: http://localhost:$ControlPort/"
Write-Host "(runs in the background; re-run this script any time to restart it)"
