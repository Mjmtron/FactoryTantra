<#
 Registers the scheduled task "FactoryTantraDesktop": when the chosen Windows user signs in, the desktop application opens by itself
 after the backend is ready. Run as Administrator, from the Factory_Server folder:
   powershell -ExecutionPolicy Bypass -File .\scripts\install_desktop_launcher.ps1                 (for the user who runs it)
   powershell -ExecutionPolicy Bypass -File .\scripts\install_desktop_launcher.ps1 -User "DOMAIN\name"
   powershell -ExecutionPolicy Bypass -File .\scripts\install_desktop_launcher.ps1 -Remove
 IMPORTANT (honest limit): a window needs a signed-in Windows session. The BACKEND starts at boot with nobody signed in (install_service.ps1);
 the DESKTOP WINDOW opens when this user signs in. For a PC that should show the desktop right after power-on, set up Windows automatic
 sign-in for that user (Sysinternals "Autologon", which stores the password encrypted by Windows) and lock the screen - read the security
 note in Windows_Server_Guide.md first. This script never stores a password.
#>
param([string]$User = "$env:USERDOMAIN\$env:USERNAME", [int]$WaitSeconds = 300, [switch]$Remove)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"
Require-Admin
$task = "FactoryTantraDesktop"
if ($Remove) { Unregister-ScheduledTask -TaskName $task -Confirm:$false -ErrorAction SilentlyContinue; Ok "task removed"; return }
$script = Join-Path $PSScriptRoot "desktop_launcher.ps1"
$ps = (Get-Command powershell.exe).Source
$act = New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`" -WaitSeconds $WaitSeconds" -WorkingDirectory $script:AppRoot
$trg = New-ScheduledTaskTrigger -AtLogOn -User $User; $trg.Delay = "PT20S"
$set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew `
         -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
$prin = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $task -Action $act -Trigger $trg -Settings $set -Principal $prin -Force | Out-Null
Ok "task '$task' registered: opens the desktop for $User at sign-in, after the backend answers on port $(Get-Port)"
Ok "log: $(Join-Path (Get-StorageDir) 'logs\desktop_launcher.log')   restart the window: powershell -File .\scripts\desktop_launcher.ps1 -Restart"
