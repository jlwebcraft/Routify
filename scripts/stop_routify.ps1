#Requires -Version 5.1
<#
.SYNOPSIS
    Stops only the verified Routify API server listening on port 8000.
.DESCRIPTION
    Identifies listener process(es) on local port 8000, verifies their command line
    references `routify.api.server`, stops only those processes, and confirms the
    port is released. Never terminates unrelated Python processes.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$PidFile  = Join-Path $RepoRoot "logs\routify_server.pid"
$ApiPort  = 8000

$conns = Get-NetTCPConnection -State Listen -LocalPort $ApiPort -ErrorAction SilentlyContinue
if (-not $conns) {
    if (Test-Path $PidFile) {
        Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue
    }
    Write-Host "[OK] No server is listening on port $ApiPort."
    exit 0
}

$pids = @($conns | Select-Object -ExpandProperty OwningProcess -Unique)
$stopped = @()

foreach ($procId in $pids) {
    $cim = Get-CimInstance Win32_Process -Filter "ProcessId = $procId" -ErrorAction SilentlyContinue
    if (-not $cim) {
        Write-Warning "[SKIP] Process $procId no longer exists."
        continue
    }
    if ($cim.CommandLine -notmatch "routify\.api\.server") {
        Write-Error "[REFUSED] PID $procId ($($cim.Name)) listening on port $ApiPort is NOT the Routify API process (command line mismatch). No process was terminated."
        exit 1
    }
    Stop-Process -Id $procId -Force -ErrorAction Stop
    $stopped += $procId
}

# Confirm port 8000 is released
$deadline = (Get-Date).AddSeconds(5)
while ((Get-Date) -lt $deadline) {
    $remaining = Get-NetTCPConnection -State Listen -LocalPort $ApiPort -ErrorAction SilentlyContinue
    if (-not $remaining) {
        if (Test-Path $PidFile) {
            Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue
        }
        Write-Host "[OK] Stopped Routify API server (PID: $($stopped -join ', ')); port $ApiPort is released."
        exit 0
    }
    Start-Sleep -Milliseconds 250
}

Write-Error "[FAIL] Port $ApiPort is still in use after stopping PID $($stopped -join ', ')."
exit 1
