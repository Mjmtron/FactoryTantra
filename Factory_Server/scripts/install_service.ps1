<#
 Installs Factory Tantra so that it starts by itself when Windows starts (no one has to log in or open a window).
   Run as Administrator, from the Factory_Server folder, AFTER scripts\install.ps1 (Python, PostgreSQL, .env, owner account) has worked:
     powershell -ExecutionPolicy Bypass -File .\scripts\install_service.ps1
 What it sets up:
   1. A dedicated local account FactoryTantraSvc (random password, not an administrator, hidden from the sign-in screen, no interactive
      or remote-desktop logon, only the "log on as a batch job" right) that owns the running server. -UseSystemAccount uses SYSTEM instead.
   2. Folder permissions: modify storage\ only, read the application, read the drawing library folders (DRAWING_ALLOWED_ROOTS).
   3. PostgreSQL and Tailscale services set to start automatically (and to restart themselves after a failure).
   4. Scheduled task "FactoryTantraServer": at Windows start-up (30 s delay), runs scripts\service_runner.py whether or not anyone is signed in,
      restarts if it ever stops, never runs twice. The runner waits for PostgreSQL, starts the backend, restarts it after crashes/hangs.
   5. Scheduled task "FactoryTantraBackup": verified backup every night at 02:00.
   6. Windows Firewall rule: the port is open only to the Tailscale range (100.64.0.0/10); add -AllowLocalNetwork to also allow the local subnet.
   7. With -ConfigurePower: never sleep/hibernate while on mains power; Fast Startup off.
 Everything is written to storage\logs\install_service.log. Re-running is safe (it updates what exists).
 NOT EXECUTED on Windows by its author: run it on the server, then work through the test list in Windows_Service_Management.md.
#>
param(
  [int]$Port = 0,
  [switch]$UseSystemAccount,
  [switch]$ConfigurePower,
  [switch]$NoFirewall,
  [switch]$AllowLocalNetwork,   # v4.3: OFF by default. Opens the port to the factory LAN / Wi-Fi as well. Workers misused factory Wi-Fi before, so the default is Tailscale only.
  [string]$AccountName = "FactoryTantraSvc"
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"
Require-Admin
if ($Port -eq 0) { $Port = Get-Port }
$script:Account = $AccountName
New-Item -ItemType Directory -Force (Join-Path (Get-StorageDir) "logs") | Out-Null
Start-Transcript -Path (Join-Path (Get-StorageDir) "logs\install_service.log") -Append | Out-Null
try {
  Say "Checks"
  if (-not (Test-Path (Join-Path $script:AppRoot ".env"))) { throw ".env not found. Run scripts\install.ps1 first." }
  $py = Get-PythonExe; Ok "Python: $py"
  $cfg = Join-Path $script:AppRoot ".venv\pyvenv.cfg"
  if ((Test-Path $cfg) -and -not $UseSystemAccount) {
    $home_ = (Select-String -Path $cfg -Pattern "^home\s*=\s*(.*)$").Matches[0].Groups[1].Value
    if ($home_ -match "\\Users\\") { throw "The virtual environment's Python lives under a user profile ($home_), which the service account cannot read. Install Python 'for all users' (C:\Program Files\...), delete .venv and run scripts\install.ps1 again - or use -UseSystemAccount." }
  }
  $pg = Get-PgService; if ($pg) { Ok "PostgreSQL service: $($pg.Name) ($($pg.Status))" } else { Warn "No PostgreSQL Windows service found: the database must be started some other way." }
  $ts = Get-TsService; if ($ts) { Ok "Tailscale service found ($($ts.Status))" } else { Warn "Tailscale is not installed: remote access will not work until it is (local use is unaffected)." }

  Say "Boot order: PostgreSQL and Tailscale start automatically"
  foreach ($s in @($pg, $ts)) {
    if ($s) {
      Set-Service -Name $s.Name -StartupType Automatic
      & sc.exe failure $s.Name reset= 86400 actions= restart/60000/restart/60000/restart/60000 | Out-Null
      if ($s.Status -ne "Running") { Start-Service $s.Name }
      Ok "$($s.Name): start type Automatic, restarts itself after a failure"
    }
  }

  $runAs = "SYSTEM"; $plain = $null
  if (-not $UseSystemAccount) {
    Say "Dedicated service account $($script:Account)"
    $chars = ([char[]]'abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789!#%+-=')
    $plain = -join (1..28 | ForEach-Object { $chars[[Security.Cryptography.RandomNumberGenerator]::GetInt32($chars.Length)] })
    $sec = ConvertTo-SecureString $plain -AsPlainText -Force
    if (Get-LocalUser -Name $script:Account -ErrorAction SilentlyContinue) {
      Set-LocalUser -Name $script:Account -Password $sec; Ok "account exists: password rotated"
    } else {
      New-LocalUser -Name $script:Account -Password $sec -PasswordNeverExpires -UserMayNotChangePassword -AccountNeverExpires `
        -Description "Runs the Factory Tantra server (no interactive logon)" | Out-Null
      Ok "account created"
    }
    # hide from the Windows sign-in screen
    $k = "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\SpecialAccounts\UserList"
    if (-not (Test-Path $k)) { New-Item -Path $k -Force | Out-Null }
    New-ItemProperty -Path $k -Name $script:Account -PropertyType DWord -Value 0 -Force | Out-Null
    function Set-UserRight([string]$Right, [string]$Acct) {
      $sid = (New-Object Security.Principal.NTAccount($Acct)).Translate([Security.Principal.SecurityIdentifier]).Value
      $inf = Join-Path $env:TEMP "ft_secpol_$PID.inf"; $sdb = Join-Path $env:TEMP "ft_secpol_$PID.sdb"
      & secedit.exe /export /cfg $inf /areas USER_RIGHTS | Out-Null
      $txt = Get-Content $inf
      if ($txt -match "^$Right\s*=") {
        if (-not (($txt | Where-Object { $_ -match "^$Right\s*=" }) -match [regex]::Escape("*$sid"))) { $txt = $txt -replace "^($Right\s*=\s*)(.*)$", "`$1`$2,*$sid" }
      } else { $txt = $txt -replace "(\[Privilege Rights\])", "`$1`r`n$Right = *$sid" }
      $txt | Set-Content $inf -Encoding Unicode
      & secedit.exe /configure /db $sdb /cfg $inf /areas USER_RIGHTS | Out-Null
      Remove-Item $inf, $sdb -ErrorAction SilentlyContinue
    }
    Set-UserRight "SeBatchLogonRight" $script:Account                 # needed to run a scheduled task while nobody is signed in
    Set-UserRight "SeDenyInteractiveLogonRight" $script:Account       # nobody can sit down and log in as this account
    Set-UserRight "SeDenyRemoteInteractiveLogonRight" $script:Account # nor via Remote Desktop
    Ok "rights: log on as batch job; denied interactive and Remote Desktop logon"

    Say "Folder permissions (least privilege)"
    & icacls.exe $script:AppRoot /grant "${env:COMPUTERNAME}\$($script:Account):(OI)(CI)RX" /T /C | Out-Null
    $st = Get-StorageDir; New-Item -ItemType Directory -Force $st | Out-Null
    & icacls.exe $st /grant "${env:COMPUTERNAME}\$($script:Account):(OI)(CI)M" /T /C | Out-Null
    Ok "read application folder; modify only $st"
    $roots = (Get-EnvValue "DRAWING_ALLOWED_ROOTS" "") -split ";" | Where-Object { $_.Trim() }
    foreach ($r in $roots) {
      if (Test-Path $r) { & icacls.exe $r /grant "${env:COMPUTERNAME}\$($script:Account):(OI)(CI)RX" /T /C | Out-Null; Ok "read access to drawing library: $r" }
      else { Warn "drawing root not found, no permission set: $r" }
    }
    $runAs = ".\$($script:Account)"
  }

  Say "Scheduled task $($script:TaskServer) (starts at Windows start-up)"
  $act = New-ScheduledTaskAction -Execute $py -Argument "-m scripts.service_runner --host 0.0.0.0 --port $Port" -WorkingDirectory $script:AppRoot
  $trg = New-ScheduledTaskTrigger -AtStartup; $trg.Delay = "PT30S"
  $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
           -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
  if ($UseSystemAccount) {
    Register-ScheduledTask -TaskName $script:TaskServer -Action $act -Trigger $trg -Settings $set -User "SYSTEM" -RunLevel Highest -Force | Out-Null
  } else {
    Register-ScheduledTask -TaskName $script:TaskServer -Action $act -Trigger $trg -Settings $set -User $runAs -Password $plain -RunLevel Limited -Force | Out-Null
  }
  Ok "registered as $runAs; restarts after failure (every minute), never two copies"

  Say "Scheduled task $($script:TaskBackup) (verified backup at 02:00)"
  $bAct = New-ScheduledTaskAction -Execute $py -Argument "-m scripts.backup" -WorkingDirectory $script:AppRoot
  $bSet = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 2)
  if ($UseSystemAccount) { Register-ScheduledTask -TaskName $script:TaskBackup -Action $bAct -Trigger (New-ScheduledTaskTrigger -Daily -At 2am) -Settings $bSet -User "SYSTEM" -RunLevel Highest -Force | Out-Null }
  else { Register-ScheduledTask -TaskName $script:TaskBackup -Action $bAct -Trigger (New-ScheduledTaskTrigger -Daily -At 2am) -Settings $bSet -User $runAs -Password $plain -RunLevel Limited -Force | Out-Null }
  Ok "registered"
  $plain = $null

  if (-not $NoFirewall) {
    Say "Windows Firewall"
    Get-NetFirewallRule -DisplayName $script:FwRule -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    $remote = @("100.64.0.0/10")
    if ($AllowLocalNetwork) { $remote += "LocalSubnet" }
    New-NetFirewallRule -DisplayName $script:FwRule -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port -Profile Any `
      -RemoteAddress $remote | Out-Null
    if ($AllowLocalNetwork) { Ok "TCP $Port allowed from the Tailscale range (100.64.0.0/10) AND the local subnet (factory LAN / Wi-Fi). Never open it to the internet." }
    else { Ok "TCP $Port allowed ONLY from the Tailscale range (100.64.0.0/10). Phones and PCs on the factory Wi-Fi cannot reach the server (add -AllowLocalNetwork to change that)." }
  }

  if ($ConfigurePower) {
    Say "Power settings (server must never sleep while on mains power)"
    & powercfg.exe /change standby-timeout-ac 0 | Out-Null
    & powercfg.exe /change hibernate-timeout-ac 0 | Out-Null
    & powercfg.exe /change disk-timeout-ac 0 | Out-Null
    & powercfg.exe /hibernate off | Out-Null
    Ok "sleep, hibernate and disk spin-down disabled on AC; Fast Startup off"
    Warn "Also set the BIOS/UEFI option 'Restore on AC Power Loss' = 'Power On' so the PC restarts by itself after a power cut (see Windows_Service_Management.md)."
  } else { Warn "Power settings not changed (use -ConfigurePower to stop the PC sleeping while on mains power)." }

  Say "Starting the server now"
  Start-ScheduledTask -TaskName $script:TaskServer
  $h = Wait-Healthy $Port 150
  if ($h) { Ok "READY: backend $($h.backend), database $($h.database), version $($h.version)"; Write-Host "`nOpen http://localhost:$Port/desktop/ on this computer." -ForegroundColor Green }
  else { Bad "The server did not answer within 150 s. See storage\logs\service.log and server.log, then scripts\server_status.ps1" ; exit 1 }
} finally { Stop-Transcript | Out-Null }
