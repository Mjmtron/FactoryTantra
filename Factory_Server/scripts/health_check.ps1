<#
 Quick health probe for you or for a monitoring task. Exit code 0 = healthy, 1 = unhealthy. -Quiet prints one line.
   .\scripts\health_check.ps1 [-Port 8000] [-Quiet] [-CheckDesktop]
 Checks: /status answers, database ok, runner alive, (optional) the desktop app page is served.
#>
param([int]$Port = 0, [switch]$Quiet, [switch]$CheckDesktop)
. "$PSScriptRoot\_common.ps1"
if ($Port -eq 0) { $Port = Get-Port }
$problems = @()
$h = Get-Health $Port
if (-not $h) { $problems += "backend does not answer /status" } elseif ($h.database -ne "ok") { $problems += "database $($h.database)" }
if (-not (Get-RunnerPid)) { $problems += "runner not running" }
if ($CheckDesktop) { try { $r = Invoke-WebRequest "http://127.0.0.1:$Port/desktop/" -UseBasicParsing -TimeoutSec 5; if ($r.StatusCode -ne 200) { $problems += "desktop app HTTP $($r.StatusCode)" } } catch { $problems += "desktop app not served" } }
if ($problems.Count -eq 0) { if ($Quiet) { Write-Host "OK" } else { Ok "healthy: backend $($h.backend), database $($h.database), version $($h.version)" }; exit 0 }
if ($Quiet) { Write-Host ("UNHEALTHY: " + ($problems -join "; ")) } else { $problems | ForEach-Object { Bad $_ } }
exit 1
