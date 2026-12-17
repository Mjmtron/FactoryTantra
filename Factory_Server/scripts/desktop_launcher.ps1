<#
 Factory Tantra - desktop launcher (v4.3). Opens the desktop application in its own app-style window once the backend answers.
   powershell -ExecutionPolicy Bypass -File .\scripts\desktop_launcher.ps1                 (normally started by the "FactoryTantraDesktop" task)
   powershell -ExecutionPolicy Bypass -File .\scripts\desktop_launcher.ps1 -Restart        (close the window and open a fresh one)
 What it does, in order:
   1. Only ONE launcher runs at a time (a Windows mutex). A second start exits at once.
   2. Waits until http://127.0.0.1:PORT/health says "ok" (up to -WaitSeconds, default 300). PostgreSQL + the backend start first at boot.
   3. Opens Microsoft Edge (or Chrome) with --app=<desktop URL> and a dedicated profile folder. If a window with that profile is
      already open it does nothing, so you never get two desktop windows.
   4. Everything is logged to storage\logs\desktop_launcher.log. If the backend never answers, it logs the reason and exits with code 2
      (Task Scheduler then tries again).
 The desktop page itself keeps checking the server and reconnects by itself if the server restarts later.
 NOT EXECUTED on Windows by its author: test it on the server (see Windows_Server_Guide.md, section 7).
#>
param([int]$WaitSeconds = 300, [string]$Url = "", [switch]$Restart)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"
$port = Get-Port
if (-not $Url) { $Url = "http://localhost:$port/desktop/" }
$logDir = Join-Path (Get-StorageDir) "logs"; New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir "desktop_launcher.log"
function Log($m) { $line = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m; Add-Content -Path $log -Value $line; Write-Host $line }
if ((Test-Path $log) -and (Get-Item $log).Length -gt 2MB) { Move-Item $log "$log.1" -Force }   # keep the log small

$profile = Join-Path $env:LOCALAPPDATA "FactoryTantra\desktop-profile"
New-Item -ItemType Directory -Force $profile | Out-Null

function Get-Browser {
  $c = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
         "$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe")
  foreach ($p in $c) { if ($p -and (Test-Path $p)) { return $p } }
  return $null
}
function Get-DesktopWindows {   # browser processes that use OUR dedicated profile folder
  Get-CimInstance Win32_Process -Filter "Name='msedge.exe' OR Name='chrome.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine -like "*$profile*" }
}

if ($Restart) {
  Log "restart requested: closing existing desktop windows"
  Get-DesktopWindows | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  Start-Sleep -Seconds 2
}

$created = $false
$mutex = New-Object System.Threading.Mutex($true, "Global\FactoryTantraDesktopLauncher", [ref]$created)
if (-not $created) { Log "another launcher is already running - exiting (no second window)"; exit 0 }
try {
  Log "launcher started; waiting for the backend at $Url (up to $WaitSeconds s)"
  $deadline = (Get-Date).AddSeconds($WaitSeconds); $ready = $false; $last = ""
  while ((Get-Date) -lt $deadline) {
    try {
      $r = Invoke-RestMethod -Uri "http://127.0.0.1:$port/health" -TimeoutSec 4
      if ($r.status -eq "ok") { $ready = $true; break }
      $last = "health answered but status is '$($r.status)'"
    } catch { $last = $_.Exception.Message }
    Start-Sleep -Seconds 3
  }
  if (-not $ready) { Log "FAILED: the backend did not become ready within $WaitSeconds s. Last problem: $last. Check storage\logs\ and 'Get-ScheduledTask FactoryTantraServer'."; exit 2 }
  Log "backend is ready"
  if (@(Get-DesktopWindows).Count -gt 0) { Log "a desktop window is already open - nothing to do"; exit 0 }
  $browser = Get-Browser
  if (-not $browser) {
    Log "no Edge/Chrome found - opening the default browser instead (a normal tab, not an app window)"
    Start-Process $Url; exit 0
  }
  Start-Process -FilePath $browser -ArgumentList @("--app=$Url", "--user-data-dir=`"$profile`"", "--no-first-run", "--disable-session-crashed-bubble", "--start-maximized")
  Log "desktop window opened with $([IO.Path]::GetFileName($browser))"
  exit 0
} catch {
  Log "FAILED: $($_.Exception.Message)"; exit 1
} finally {
  if ($created) { $mutex.ReleaseMutex() }; $mutex.Dispose()
}
