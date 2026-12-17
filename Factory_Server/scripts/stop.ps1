Set-Location (Split-Path -Parent $PSScriptRoot)
if (Test-Path storage\tantra.pid) { $id = Get-Content storage\tantra.pid; Stop-Process -Id $id -ErrorAction SilentlyContinue; Remove-Item storage\tantra.pid; Write-Host "Stopped" } else { Write-Host "Not running" }
