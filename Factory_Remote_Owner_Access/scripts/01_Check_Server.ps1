<#
 Factory Tantra - Remote access pre-check (read-only: changes nothing).
 Run on the FACTORY SERVER in PowerShell:   .\01_Check_Server.ps1 [-ServerUrl http://127.0.0.1:8000]
#>
param([string]$ServerUrl = 'http://127.0.0.1:8000')
$ErrorActionPreference = 'Continue'
$fail = 0
function Pass($m) { Write-Host "  [PASS] $m" -ForegroundColor Green }
function Warn($m) { Write-Host "  [WARN] $m" -ForegroundColor Yellow }
function Fail($m) { Write-Host "  [FAIL] $m" -ForegroundColor Red; $script:fail++ }

Write-Host "Factory Tantra - remote access pre-check"
try {
  $r = Invoke-RestMethod -Uri "$ServerUrl/health" -TimeoutSec 8
  Pass "Server answers on $ServerUrl"
} catch { Fail "Server does not answer on $ServerUrl - start it first (scripts\start.ps1)" }

try {
  $h = Invoke-WebRequest -Uri "$ServerUrl/owner-console/" -UseBasicParsing -TimeoutSec 8
  if ($h.StatusCode -eq 200) { Pass "Owner console page is served by the server (/owner-console/)" } else { Fail "Owner console returned HTTP $($h.StatusCode)" }
  if ($h.Headers['Content-Security-Policy']) { Pass "Content-Security-Policy header present" } else { Fail "No Content-Security-Policy header - the server is older than V3.0" }
} catch { Fail "Owner console not reachable: $($_.Exception.Message)" }

# PostgreSQL must listen on this computer only
$pg = Get-NetTCPConnection -State Listen -LocalPort 5432 -ErrorAction SilentlyContinue
if (-not $pg) { Warn "Nothing listens on 5432 here (PostgreSQL on another computer or a different port?)" }
else {
  $bad = $pg | Where-Object { $_.LocalAddress -notin @('127.0.0.1', '::1') }
  if ($bad) { Fail "PostgreSQL listens on $($bad.LocalAddress -join ', '). Set listen_addresses = 'localhost' in postgresql.conf and restart the service." }
  else { Pass "PostgreSQL listens on localhost only" }
}

$api = Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue
if ($api) { Pass "Factory Tantra API listens on port 8000 ($(($api.LocalAddress | Sort-Object -Unique) -join ', '))" } else { Warn "Port 8000 is not listening" }

# any firewall rule that opens 5432 or 3389 to everybody?
$rules = Get-NetFirewallRule -Direction Inbound -Enabled True -Action Allow -ErrorAction SilentlyContinue
foreach ($p in 5432, 3389) {
  $open = foreach ($rule in $rules) {
    $pf = $rule | Get-NetFirewallPortFilter
    if ($pf.LocalPort -contains "$p") { $af = $rule | Get-NetFirewallAddressFilter; if ($af.RemoteAddress -contains 'Any') { $rule.DisplayName } }
  }
  if ($open) { Fail "Firewall rule(s) open port $p to ANY address: $($open -join '; ')" } else { Pass "No firewall rule opens port $p to every address" }
}
$caddy = Get-Command caddy -ErrorAction SilentlyContinue
if (-not $caddy -and -not (Test-Path 'C:\FactoryTantra\caddy\caddy.exe')) { Warn "Caddy (HTTPS proxy) is not installed yet - run 02_Install_Caddy.ps1" } else { Pass "Caddy is installed" }

if ($fail -gt 0) { Write-Host "`n$fail problem(s) found. Fix them before exposing anything." -ForegroundColor Red; exit 1 }
Write-Host "`nPre-check finished without failures." -ForegroundColor Green
