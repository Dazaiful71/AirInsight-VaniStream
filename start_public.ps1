# Put VaniStream online from this PC, free, through a Cloudflare quick tunnel.
#   Right-click > Run with PowerShell, or:  powershell -ExecutionPolicy Bypass -File .\start_public.ps1
# Prints a public https://....trycloudflare.com link. The site is online while this window stays open;
# press Enter (or close the window) to take it offline. The link is new every time.
param([int]$Port = 8000, [switch]$TestOnly)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
if (-not (Test-Path $py)) { $py = 'python' }
$cf = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $cf) { $cf = "${env:ProgramFiles(x86)}\cloudflared\cloudflared.exe" }
if (-not (Test-Path $cf)) { throw 'cloudflared is not installed. Run: winget install --id Cloudflare.cloudflared -e' }

# Public-deployment settings (see README "Deployment").
$env:VANI_PUBLIC_MODE = '1'          # hide live-ingestion controls
$env:VANI_TRUST_PROXY = '1'          # rate-limit by visitor address
$env:VANI_DATE_ANCHOR = 'corpus'     # "yesterday" = day before the newest indexed date
$env:VANI_CHAT_GLOBAL_PER_DAY = '1000'
if (-not $env:GEMINI_MODEL) { $env:GEMINI_MODEL = 'gemini-flash-lite-latest' }

$logDir = Join-Path $env:TEMP 'vanistream'
New-Item -ItemType Directory -Force $logDir | Out-Null
$srvOut = Join-Path $logDir 'server.out.log'; $srvErr = Join-Path $logDir 'server.err.log'
$cfOut = Join-Path $logDir 'tunnel.out.log'; $cfErr = Join-Path $logDir 'tunnel.err.log'
Remove-Item $cfOut, $cfErr -ErrorAction SilentlyContinue

$srv = $null; $tun = $null
try {
    Write-Host "Starting VaniStream on port $Port (loading models takes up to a minute)..."
    $srv = Start-Process $py -ArgumentList '-m', 'uvicorn', 'chatbot_api:app', '--host', '127.0.0.1', '--port', "$Port", '--workers', '1' `
        -PassThru -WindowStyle Hidden -RedirectStandardOutput $srvOut -RedirectStandardError $srvErr
    $up = $false
    for ($i = 0; $i -lt 120 -and -not $up; $i++) {
        Start-Sleep -Seconds 2
        if ($srv.HasExited) { throw "The server stopped while starting. See $srvErr" }
        try { Invoke-WebRequest "http://127.0.0.1:$Port/health" -UseBasicParsing -TimeoutSec 5 | Out-Null; $up = $true } catch {}
    }
    if (-not $up) { throw "The server did not start within 4 minutes. See $srvErr" }

    Write-Host 'Opening the public tunnel...'
    $tun = Start-Process $cf -ArgumentList 'tunnel', '--no-autoupdate', '--url', "http://127.0.0.1:$Port" `
        -PassThru -WindowStyle Hidden -RedirectStandardOutput $cfOut -RedirectStandardError $cfErr
    $url = $null
    for ($i = 0; $i -lt 45 -and -not $url; $i++) {
        Start-Sleep -Seconds 2
        $m = Select-String -Path $cfErr -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($m) { $url = $m.Matches[0].Value }
    }
    if (-not $url) { throw "No tunnel link from Cloudflare. See $cfErr" }
    for ($i = 0; $i -lt 15; $i++) {   # the new hostname can take a few seconds to resolve
        try { Invoke-WebRequest "$url/health" -UseBasicParsing -TimeoutSec 10 | Out-Null; break } catch { Start-Sleep -Seconds 2 }
    }

    Write-Host ''
    Write-Host '  VaniStream is online:' -ForegroundColor Green
    Write-Host "  $url" -ForegroundColor Cyan
    Write-Host ''
    if ($TestOnly) { return }
    Start-Process $url
    Read-Host 'Keep this window open. Press Enter to take the site offline'
}
finally {
    foreach ($p in @($tun, $srv)) { if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } }
    Write-Host 'Stopped.'
}
