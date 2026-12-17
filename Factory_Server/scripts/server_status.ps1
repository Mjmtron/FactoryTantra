<#
 Shows everything that matters about the server at a glance: start-up task, runner, backend answer, PostgreSQL, Tailscale, disk, recent log.
 Exit code 0 = the backend answers and PostgreSQL is reachable; 1 = something is wrong.   .\scripts\server_status.ps1
#>
. "$PSScriptRoot\_common.ps1"
$port = Get-Port; $bad = 0
Say "Factory Tantra server status"
if (Task-Exists $script:TaskServer) { $t = Get-ScheduledTask -TaskName $script:TaskServer; $i = Get-ScheduledTaskInfo -TaskName $script:TaskServer
  Ok "start-up task installed (state $($t.State), last run $($i.LastRunTime), last result $($i.LastTaskResult))" } else { Warn "start-up task NOT installed (scripts\install_service.ps1)" }
$rp = Get-RunnerPid
if ($rp) { Ok "runner process alive (pid $rp)" } else { Bad "runner is NOT running"; $bad = 1 }
$s = Get-State
if ($s) { Write-Host ("  runner state: {0}; backend pid {1}; restarts {2}; last event: {3}" -f $s.state, $s.child_pid, $s.restarts, $s.last_event) } else { Warn "no service_state.json yet" }
$h = Get-Health $port
if ($h) { Ok "backend answers on port $port (version $($h.version), database $($h.database))"; if ($h.database -ne "ok") { Bad "PostgreSQL is not reachable from the backend"; $bad = 1 } }
else { Bad "backend does NOT answer on http://127.0.0.1:$port/status"; $bad = 1 }
$pg = Get-PgService
if ($pg) { if ($pg.Status -eq "Running") { Ok "PostgreSQL service $($pg.Name): Running (start type $($pg.StartType))" } else { Bad "PostgreSQL service $($pg.Name): $($pg.Status)"; $bad = 1 } } else { Warn "no PostgreSQL Windows service found" }
$ts = Get-TsService
if ($ts) { if ($ts.Status -eq "Running") { Ok "Tailscale service: Running (start type $($ts.StartType))" } else { Warn "Tailscale service: $($ts.Status)  (remote access will not work)" } } else { Warn "Tailscale not installed" }
try { $d = Get-PSDrive -Name ((Get-StorageDir)[0]); Ok ("disk {0}: {1:N1} GB free" -f $d.Name, ($d.Free / 1GB)) } catch { }
$log = Join-Path (Get-StorageDir) "logs\service.log"
if (Test-Path $log) { Write-Host "`n  last log lines ($log):"; Get-Content $log -Tail 6 | ForEach-Object { Write-Host "    $_" } }
exit $bad
