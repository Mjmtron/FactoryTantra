<# Stops the server cleanly and starts it again.   .\scripts\restart_server.ps1 #>
$ErrorActionPreference = "Stop"
& "$PSScriptRoot\stop_server.ps1"
Start-Sleep -Seconds 2
& "$PSScriptRoot\start_server.ps1"
exit $LASTEXITCODE
