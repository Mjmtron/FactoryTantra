<#
 Starts the server. If the start-up task is installed (install_service.ps1) it starts that task; otherwise it starts the runner for
 this Windows session (hidden window). Safe to run twice: a second start is refused by the runner.
   .\scripts\start_server.ps1 [-Wait 120]
#>
param([int]$Wait = 120)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"
$port = Get-Port
if (Get-RunnerPid) { Ok "Already running (runner pid $(Get-RunnerPid))."; $h = Get-Health $port; if ($h) { Ok "backend $($h.backend), database $($h.database)" }; exit 0 }
if (Task-Exists $script:TaskServer) {
  Say "Starting scheduled task $($script:TaskServer)"
  Start-ScheduledTask -TaskName $script:TaskServer
} else {
  Warn "The start-up task is not installed (run scripts\install_service.ps1 as Administrator). Starting for this session only."
  $py = Get-PythonExe
  Start-Process -FilePath $py -ArgumentList @("-m", "scripts.service_runner", "--host", "0.0.0.0", "--port", "$port") -WorkingDirectory $script:AppRoot -WindowStyle Hidden | Out-Null
}
$h = Wait-Healthy $port $Wait
if ($h) { Ok "READY: backend $($h.backend), database $($h.database), version $($h.version)"; exit 0 }
Bad "No answer from /status within $Wait s. Run scripts\server_status.ps1 and read storage\logs\service.log"
exit 1
