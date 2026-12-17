<#
 Stops the server CLEANLY: asks the runner to stop (it stops the backend gracefully), waits for it, and only then, if it does not stop,
 ends the task. Does not remove the start-up task: the server starts again at the next Windows start-up (use uninstall_service.ps1 for that).
   .\scripts\stop_server.ps1 [-Wait 45]
#>
param([int]$Wait = 45)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"
$st = Get-StorageDir
$rpid = Get-RunnerPid
if (-not $rpid) { Ok "The server is not running."; exit 0 }
Say "Asking the server to stop (pid $rpid)"
New-Item -ItemType Directory -Force $st | Out-Null
Set-Content -Path (Join-Path $st "stop.flag") -Value "stop"            # the runner polls this file every second
$t0 = Get-Date
while (((Get-Date) - $t0).TotalSeconds -lt $Wait -and (Get-Process -Id $rpid -ErrorAction SilentlyContinue)) { Start-Sleep -Milliseconds 500 }
if (Get-Process -Id $rpid -ErrorAction SilentlyContinue) {
  Warn "Did not stop within $Wait s: ending it."
  if (Task-Exists $script:TaskServer) { Stop-ScheduledTask -TaskName $script:TaskServer -ErrorAction SilentlyContinue }
  Stop-Process -Id $rpid -Force -ErrorAction SilentlyContinue
  Remove-Item (Join-Path $st "stop.flag") -ErrorAction SilentlyContinue
  Bad "Stopped by force (the backend may have been interrupted mid-request)."; exit 1
}
Ok "Server stopped cleanly."
exit 0
