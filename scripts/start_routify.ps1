#Requires -Version 5.1
<#
.SYNOPSIS
    Starts the integrated Routify HTTP/API server on http://127.0.0.1:8000/ independently.
.DESCRIPTION
    Checks PostgreSQL availability (127.0.0.1:5432), reuses an already-healthy Routify
    instance on port 8000 without launching duplicates, otherwise starts
    `python -m routify.api.server` detached with PYTHONPATH=src and log redirection,
    verifies health, and returns control immediately.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$LogDir   = Join-Path $RepoRoot "logs"
$StdOut   = Join-Path $LogDir "routify_server.log"
$StdErr   = Join-Path $LogDir "routify_server.err.log"
$PidFile  = Join-Path $LogDir "routify_server.pid"
$ApiHost  = "127.0.0.1"
$ApiPort  = 8000
$DbHost   = "127.0.0.1"
$DbPort   = 5432
$BaseUrl  = "http://${ApiHost}:${ApiPort}"

function Test-TcpPort {
    param([string]$TargetHost, [int]$TargetPort, [int]$TimeoutMs = 2000)
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect($TargetHost, $TargetPort, $null, $null)
        if (-not $iar.AsyncWaitHandle.WaitOne($TimeoutMs, $false)) {
            return $false
        }
        $client.EndConnect($iar)
        return $true
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

function Test-RoutifyHealth {
    param([string]$Url)
    try {
        $homeResp = Invoke-WebRequest -Uri "$Url/" -Method Get -TimeoutSec 3 -UseBasicParsing
        if ($homeResp.StatusCode -ne 200 -or $homeResp.Content -notmatch "Routify") {
            return $false
        }
        $stopsResp = Invoke-WebRequest -Uri "$Url/api/stops" -Method Get -TimeoutSec 5 -UseBasicParsing
        if ($stopsResp.StatusCode -ne 200) {
            return $false
        }
        $json = $stopsResp.Content | ConvertFrom-Json
        return ($null -ne $json.stops)
    } catch {
        return $false
    }
}

function Get-PortListenerPids {
    param([int]$Port)
    $conns = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue
    if (-not $conns) {
        return @()
    }
    return @($conns | Select-Object -ExpandProperty OwningProcess -Unique)
}

function Get-RoutifyPython {
    $venvPy = Join-Path $RepoRoot ".venv\Scripts\python.exe"
    if (Test-Path $venvPy) {
        return $venvPy
    }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) {
        return $cmd.Source
    }
    throw "Python interpreter not found. Create .venv or add python to PATH."
}

# 1. Verify PostgreSQL reachability
if (-not (Test-TcpPort -TargetHost $DbHost -TargetPort $DbPort)) {
    Write-Error "[FAIL] PostgreSQL is not reachable at ${DbHost}:${DbPort}. Start PostgreSQL 18.4 before launching Routify."
    exit 1
}
Write-Host "[OK] PostgreSQL is reachable at ${DbHost}:${DbPort}."

# 2. Check whether port 8000 already hosts a healthy Routify instance
$existingPids = Get-PortListenerPids -Port $ApiPort
if ($existingPids.Count -gt 0) {
    if (Test-RoutifyHealth -Url $BaseUrl) {
        Write-Host "[OK] Reusing healthy Routify server at $BaseUrl/ (PID: $($existingPids -join ', '))."
        exit 0
    }
    Write-Error "[FAIL] Port $ApiPort is already occupied by an unhealthy or unrelated process (PID: $($existingPids -join ', ')). Stop or reconfigure it before starting Routify."
    exit 1
}

# 3. Ensure log directory exists and launch detached server
if (-not (Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
}

$pythonExe = Get-RoutifyPython
$srcPath   = Join-Path $RepoRoot "src"
$prevPyPath = $env:PYTHONPATH

try {
    $env:PYTHONPATH = $srcPath
    $proc = Start-Process `
        -FilePath $pythonExe `
        -ArgumentList @("-m", "routify.api.server") `
        -WorkingDirectory $RepoRoot `
        -WindowStyle Hidden `
        -RedirectStandardOutput $StdOut `
        -RedirectStandardError $StdErr `
        -PassThru
} finally {
    if ($null -eq $prevPyPath) {
        Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    } else {
        $env:PYTHONPATH = $prevPyPath
    }
}

$proc.Id | Set-Content -Path $PidFile -Encoding ascii

# 4. Wait briefly for startup health verification, then return immediately
$deadline = (Get-Date).AddSeconds(15)
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 400
    if ($proc.HasExited) {
        Write-Error "[FAIL] Routify server exited early (code $($proc.ExitCode)). Inspect $StdErr"
        exit 1
    }
    if (Test-RoutifyHealth -Url $BaseUrl) {
        Write-Host "[OK] Routify server started independently at $BaseUrl/ (PID: $($proc.Id))."
        Write-Host "     Logs: $StdOut | $StdErr"
        exit 0
    }
}

Write-Error "[FAIL] Routify server (PID: $($proc.Id)) did not pass health checks within 15s. Inspect $StdErr"
exit 1
