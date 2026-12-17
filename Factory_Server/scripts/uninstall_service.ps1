<#
 Removes the automatic start-up of Factory Tantra (run as Administrator). Your data (database, storage\, backups) is NOT touched.
   powershell -ExecutionPolicy Bypass -File .\scripts\uninstall_service.ps1 [-RemoveAccount] [-KeepBackupTask]
 NOT EXECUTED on Windows by its author: see Windows_Service_Management.md for the test list.
#>
param([switch]$RemoveAccount, [switch]$KeepBackupTask, [string]$AccountName = "FactoryTantraSvc")
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"
Require-Admin
$script:Account = $AccountName
Say "Stopping the server cleanly"
& "$PSScriptRoot\stop_server.ps1"
Say "Removing scheduled tasks"
foreach ($t in @($script:TaskServer) + $(if (-not $KeepBackupTask) { @($script:TaskBackup) } else { @() })) {
  if (Task-Exists $t) { Unregister-ScheduledTask -TaskName $t -Confirm:$false; Ok "removed task $t" } else { Ok "task $t was not installed" }
}
Say "Removing firewall rule"
Get-NetFirewallRule -DisplayName $script:FwRule -ErrorAction SilentlyContinue | Remove-NetFirewallRule
Ok "firewall rule removed"
if ($RemoveAccount) {
  if (Get-LocalUser -Name $script:Account -ErrorAction SilentlyContinue) { Remove-LocalUser -Name $script:Account; Ok "account $($script:Account) removed" }
  $k = "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\SpecialAccounts\UserList"
  if (Test-Path $k) { Remove-ItemProperty -Path $k -Name $script:Account -ErrorAction SilentlyContinue }
} else { Write-Host "  (the account $($script:Account) was kept; use -RemoveAccount to delete it)" }
Write-Host "`nFactory Tantra will no longer start by itself. PostgreSQL and Tailscale settings were left as they are." -ForegroundColor Green
