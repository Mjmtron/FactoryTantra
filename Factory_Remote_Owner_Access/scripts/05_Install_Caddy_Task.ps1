<#
 Runs Caddy automatically at every boot (Windows Scheduled Task, SYSTEM account) and starts it now. Administrator PowerShell.
 Needs C:\FactoryTantra\caddy\Caddyfile (copy one of config\Caddyfile.*.example and edit it).
#>
param([string]$Dir = 'C:\FactoryTantra\caddy')
$ErrorActionPreference = 'Stop'
if (-not (Test-Path "$Dir\caddy.exe")) { throw "Run 02_Install_Caddy.ps1 first" }
if (-not (Test-Path "$Dir\Caddyfile")) { throw "$Dir\Caddyfile is missing - copy config\Caddyfile.lan.example there and edit it" }
$env:CADDY_DATA = "$Dir\data"; $env:CADDY_LOGS = "$Dir\logs"
& "$Dir\caddy.exe" validate --config "$Dir\Caddyfile" --adapter caddyfile
if ($LASTEXITCODE -ne 0) { throw "The Caddyfile is not valid - nothing was installed" }
$cmd = "set CADDY_DATA=$Dir\data&& set CADDY_LOGS=$Dir\logs&& `"$Dir\caddy.exe`" run --config `"$Dir\Caddyfile`" --adapter caddyfile"
$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c $cmd"
$trigger = New-ScheduledTaskTrigger -AtStartup
$settings = New-ScheduledTaskSettingsSet -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable
Unregister-ScheduledTask -TaskName 'FactoryTantraCaddy' -Confirm:$false -ErrorAction SilentlyContinue
Register-ScheduledTask -TaskName 'FactoryTantraCaddy' -Action $action -Trigger $trigger -Settings $settings -User 'SYSTEM' -RunLevel Highest | Out-Null
Start-ScheduledTask -TaskName 'FactoryTantraCaddy'
Start-Sleep 5
Write-Host "Caddy task installed and started. Check: https://<your-name>/owner-console/"
