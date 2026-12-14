<#
.SYNOPSIS
  Pull the latest NewsOnAIR articles and bulletins into VaniStream (incremental: already-indexed items are skipped).

.DESCRIPTION
  If the VaniStream server is running on this PC, the update runs inside it (POST /ingest/run with the
  admin token from .env), so the live index sees the new items at once. Otherwise newsonair_ingest.py runs
  directly. Use -Register once to run it every day automatically with Windows Task Scheduler (free, local).

.EXAMPLE
  .\daily_update.ps1                       # update now
  .\daily_update.ps1 -Articles 60 -Broadcasts 4
  .\daily_update.ps1 -Register -At 07:30   # every day at 07:30
  .\daily_update.ps1 -Unregister
#>
param(
    [int]$Articles = 40,
    [int]$Broadcasts = 3,
    [int]$Port = 8000,
    [string]$Python = "python",
    [switch]$Register,
    [string]$At = "07:30",
    [switch]$Unregister
)
$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$TaskName = "VaniStream daily update"

if ($Unregister) {
    schtasks /Delete /TN $TaskName /F | Out-Null
    Write-Host "Removed the scheduled task '$TaskName'."
    return
}
if ($Register) {
    $cmd = "powershell -NoProfile -ExecutionPolicy Bypass -File `"$Root\daily_update.ps1`" -Articles $Articles -Broadcasts $Broadcasts -Port $Port -Python `"$Python`""
    schtasks /Create /TN $TaskName /TR $cmd /SC DAILY /ST $At /F | Out-Null
    Write-Host "Scheduled '$TaskName' every day at $At. Remove it with: .\daily_update.ps1 -Unregister"
    return
}

New-Item -ItemType Directory -Force -Path "$Root\logs" | Out-Null
$log = "$Root\logs\daily_update.log"
function Write-Log($msg) { $line = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg; Write-Host $line; Add-Content -Path $log -Value $line }

function Get-EnvValue($name) {
    $envFile = Join-Path $Root ".env"
    if (-not (Test-Path $envFile)) { return $null }
    foreach ($l in Get-Content $envFile) {
        if ($l -match "^\s*$name\s*=\s*(.*)$") { return $Matches[1].Trim().Trim('"').Trim("'") }
    }
    return $null
}

$serverUp = $false
try { Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 5 | Out-Null; $serverUp = $true } catch {}

if ($serverUp) {
    $token = Get-EnvValue "INGEST_ADMIN_TOKEN"
    if (-not $token) { Write-Log "Server is running but INGEST_ADMIN_TOKEN is not set in .env; cannot start the job through it."; exit 1 }
    $body = @{ articles = $Articles; broadcasts = $Broadcasts } | ConvertTo-Json
    $r = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:$Port/ingest/run" -Body $body -ContentType "application/json" `
        -Headers @{ "X-Admin-Token" = $token }
    Write-Log "Started job $($r.job_id) in the running server (articles=$($r.articles), broadcasts=$($r.broadcasts)). Progress: Data tab or /ingest/status."
} else {
    Write-Log "Server not running: running newsonair_ingest.py directly (articles=$Articles, broadcasts=$Broadcasts)."
    Push-Location $Root
    try {
        & $Python newsonair_ingest.py --articles $Articles --broadcasts $Broadcasts 2>&1 | Tee-Object -FilePath $log -Append
        Write-Log "Finished with exit code $LASTEXITCODE."
    } finally { Pop-Location }
}
