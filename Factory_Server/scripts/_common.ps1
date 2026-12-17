# Shared helpers for the Factory Tantra Windows scripts (dot-sourced: . "$PSScriptRoot\_common.ps1").
# NOTE: the V4.0 PowerShell scripts were written for Windows 11 / PowerShell 5.1 and reviewed, but could NOT be executed in the build
# environment (no Windows). Follow the test list in Windows_Service_Management.md on the real server and report anything that differs.
Set-StrictMode -Version 2
$script:AppRoot    = Split-Path -Parent $PSScriptRoot
$script:TaskServer = "FactoryTantraServer"
$script:TaskBackup = "FactoryTantraBackup"
$script:Account    = "FactoryTantraSvc"
$script:FwRule     = "Factory Tantra (TCP)"

function Say($m)  { Write-Host "`n==> $m" -ForegroundColor Cyan }
function Ok($m)   { Write-Host "  [ OK ] $m" -ForegroundColor Green }
function Warn($m) { Write-Host "  [WARN] $m" -ForegroundColor Yellow }
function Bad($m)  { Write-Host "  [FAIL] $m" -ForegroundColor Red }

function Test-Admin {
  $id = [Security.Principal.WindowsIdentity]::GetCurrent()
  return (New-Object Security.Principal.WindowsPrincipal($id)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}
function Require-Admin { if (-not (Test-Admin)) { throw "Run this script as Administrator (right-click PowerShell > Run as administrator)." } }

function Get-EnvValue([string]$Name, [string]$Default = "") {
  $f = Join-Path $script:AppRoot ".env"
  if (Test-Path $f) {
    $m = Select-String -Path $f -Pattern "^\s*$Name\s*=\s*(.*)$" | Select-Object -First 1
    if ($m) { return $m.Matches[0].Groups[1].Value.Trim().Trim('"') }
  }
  return $Default
}
function Get-Port { $p = Get-EnvValue "PORT" "8000"; if ($p -match '^\d+$') { return [int]$p } else { return 8000 } }

function Get-PythonExe {
  $venv = Join-Path $script:AppRoot ".venv\Scripts\python.exe"
  if (Test-Path $venv) { return (Resolve-Path $venv).Path }
  $c = Get-Command python -ErrorAction SilentlyContinue
  if ($c) { return $c.Source }
  $c = Get-Command py -ErrorAction SilentlyContinue
  if ($c) { return (& $c.Source -3 -c "import sys;print(sys.executable)").Trim() }
  throw "Python was not found. Install Python 3.10+ (for all users) and run scripts\install.ps1 first."
}

function Get-StorageDir {
  $d = Get-EnvValue "STORAGE_DIR" "storage"
  if ([IO.Path]::IsPathRooted($d)) { return $d } else { return (Join-Path $script:AppRoot $d) }
}
function Get-State {
  $f = Join-Path (Get-StorageDir) "service_state.json"
  if (Test-Path $f) { try { return Get-Content $f -Raw | ConvertFrom-Json } catch { return $null } }
  return $null
}
function Get-RunnerPid {
  # The runner holds an exclusive lock on storage\tantra.lock and writes its pid into it.
  $f = Join-Path (Get-StorageDir) "tantra.lock"
  if (-not (Test-Path $f)) { return $null }
  try {
    $fs = [IO.File]::Open($f, 'Open', 'Read', 'ReadWrite')   # allowed even while the runner has it locked
    $sr = New-Object IO.StreamReader($fs); $txt = $sr.ReadToEnd().Trim(); $sr.Close(); $fs.Close()
  } catch { return $null }
  if ($txt -match '^\d+$') { $p = Get-Process -Id ([int]$txt) -ErrorAction SilentlyContinue; if ($p) { return [int]$txt } }
  return $null
}
function Get-Health([int]$Port) {
  try { return Invoke-RestMethod -Uri "http://127.0.0.1:$Port/status" -TimeoutSec 5 } catch { return $null }
}
function Wait-Healthy([int]$Port, [int]$Seconds = 120) {
  $t0 = Get-Date
  while (((Get-Date) - $t0).TotalSeconds -lt $Seconds) {
    $h = Get-Health $Port
    if ($h -and $h.backend -eq "ok") { return $h }
    Start-Sleep -Seconds 2
  }
  return $null
}
function Get-PgService { return Get-Service | Where-Object { $_.Name -like "postgresql*" } | Sort-Object Name -Descending | Select-Object -First 1 }
function Get-TsService { return Get-Service -Name "Tailscale" -ErrorAction SilentlyContinue }
function Task-Exists([string]$Name) { return [bool](Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue) }
