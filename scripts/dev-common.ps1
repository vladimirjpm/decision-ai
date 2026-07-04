# Shared helpers for scripts/dev-*.ps1. Dot-source, don't run directly:
#   . "$PSScriptRoot\dev-common.ps1"

function Stop-PortOwner {
    <#
    Kills whatever process is listening on $Port, if any. Windows leaves stale
    LISTEN sockets behind after a killed/crashed uvicorn --reload or vite
    process (see CLAUDE.md's zombie-socket note) — re-running dev-start.ps1
    would otherwise silently bind nothing and serve old code from the zombie.
    #>
    param([Parameter(Mandatory)][int]$Port)
    $conns = Get-NetTCPConnection -LocalPort $Port -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
        try {
            $proc = Get-Process -Id $c.OwningProcess -ErrorAction Stop
            Write-Host "  killing stale process on :$Port -> $($proc.ProcessName) (PID $($proc.Id))"
            Stop-Process -Id $proc.Id -Force -Confirm:$false
        } catch {}
    }
}

function Test-PortOpen {
    param([Parameter(Mandatory)][int]$Port)
    return [bool](Get-NetTCPConnection -LocalPort $Port -ErrorAction SilentlyContinue)
}
