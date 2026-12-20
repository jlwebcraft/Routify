#Requires -Version 5.1
<#
.SYNOPSIS
    Checks health of PostgreSQL, Routify integrated API server, frontend, and stop API.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$ApiHost  = "127.0.0.1"
$ApiPort  = 8000
$DbHost   = "127.0.0.1"
$DbPort   = 5432
$BaseUrl  = "http://${ApiHost}:${ApiPort}"
$AllPass  = $true

function Report-Check {
    param([bool]$Ok, [string]$Label, [string]$Detail)
    if ($Ok) {
        Write-Host "[PASS] $Label - $Detail"
    } else {
        Write-Host "[FAIL] $Label - $Detail"
        $script:AllPass = $false
    }
}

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

# 1. PostgreSQL availability
$pgOk = Test-TcpPort -TargetHost $DbHost -TargetPort $DbPort
Report-Check $pgOk "PostgreSQL" ($(if ($pgOk) { "Reachable at ${DbHost}:${DbPort}" } else { "Not reachable at ${DbHost}:${DbPort}" }))

# 2. Integrated API process on port 8000
$conns = Get-NetTCPConnection -State Listen -LocalPort $ApiPort -ErrorAction SilentlyContinue
$apiProcOk = $false
$apiProcDetail = "Nothing listening on port $ApiPort"
if ($conns) {
    $pids = @($conns | Select-Object -ExpandProperty OwningProcess -Unique)
    $matched = @()
    foreach ($p in $pids) {
        $cim = Get-CimInstance Win32_Process -Filter "ProcessId = $p" -ErrorAction SilentlyContinue
        if ($cim -and $cim.CommandLine -match "routify\.api\.server") {
            $matched += $p
        }
    }
    if ($matched.Count -gt 0) {
        $apiProcOk = $true
        $apiProcDetail = "Listening on $BaseUrl/ (PID: $($matched -join ', '))"
    } else {
        $apiProcDetail = "Port $ApiPort occupied by non-Routify process (PID: $($pids -join ', '))"
    }
}
Report-Check $apiProcOk "API process" $apiProcDetail

# 3. Frontend availability
$feOk = $false
$feDetail = "Unavailable"
try {
    $resp = Invoke-WebRequest -Uri "$BaseUrl/" -Method Get -TimeoutSec 3 -UseBasicParsing
    if ($resp.StatusCode -eq 200 -and $resp.Content -match "Routify") {
        $feOk = $true
        $feDetail = "HTTP 200 at $BaseUrl/"
    } else {
        $feDetail = "Unexpected status $($resp.StatusCode) or content"
    }
} catch {
    $feDetail = $_.Exception.Message
}
Report-Check $feOk "Frontend" $feDetail

# 4. Stop API availability
$stopsOk = $false
$stopsDetail = "Unavailable"
try {
    $resp = Invoke-WebRequest -Uri "$BaseUrl/api/stops" -Method Get -TimeoutSec 5 -UseBasicParsing
    $data = $resp.Content | ConvertFrom-Json
    if ($resp.StatusCode -eq 200 -and $null -ne $data.stops) {
        $count = @($data.stops).Count
        $stopsOk = $true
        $stopsDetail = "HTTP 200 ($count stops returned)"
    } else {
        $stopsDetail = "Unexpected status $($resp.StatusCode) or JSON payload"
    }
} catch {
    $stopsDetail = $_.Exception.Message
}
Report-Check $stopsOk "Stop API" $stopsDetail

# 5. Same-origin integration check
$apiJsPath = Join-Path $RepoRoot "frontend\js\api.js"
$originOk = $false
$originDetail = "frontend/js/api.js missing"
if (Test-Path $apiJsPath) {
    $apiJs = Get-Content -Path $apiJsPath -Raw
    $hasSameOrigin = ($apiJs -match 'credentials:\s*"same-origin"') -and ($apiJs -match 'startsWith\("/api/"\)')
    $noPort5500 = $apiJs -notmatch '5500'
    if ($hasSameOrigin -and $noPort5500 -and $feOk -and $stopsOk) {
        $originOk = $true
        $originDetail = "Same-origin ($BaseUrl/) serves both UI and /api/*"
    } else {
        $originDetail = "Same-origin contract or server check failed"
    }
}
Report-Check $originOk "Integrated origin" $originDetail

if ($AllPass) {
    Write-Host "`nOVERALL: PASS"
    exit 0
} else {
    Write-Host "`nOVERALL: FAIL"
    exit 1
}
