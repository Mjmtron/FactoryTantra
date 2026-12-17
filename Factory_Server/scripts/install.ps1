<#
 Factory Tantra server installer for Windows (PowerShell 5.1+, run as Administrator).
 Prerequisites: Python 3.10+ (python.org, tick "Add to PATH") and PostgreSQL 14+ (EnterpriseDB installer; remember the
 'postgres' superuser password). Then:
   powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1 -OwnerUser owner -OwnerName "Factory Owner"
 Optional: -Service installs auto-start at boot (Task Scheduler) and a nightly backup task.
 NOTE: written to be reviewed - this script was NOT executed in the authoring environment (no Windows available).
#>
param(
  [Parameter(Mandatory=$true)][string]$OwnerUser,
  [Parameter(Mandatory=$true)][string]$OwnerName,
  [string]$DbName = "factory_tantra", [string]$DbUser = "tantra", [int]$Port = 8000, [switch]$Service
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
function Say($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }
function RandomToken($n) { $b = New-Object byte[] $n; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); ([Convert]::ToBase64String($b) -replace '[+/=]','x') }

if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw "Python not found. Install Python 3.10+ and tick 'Add to PATH'." }
$psql = (Get-Command psql -ErrorAction SilentlyContinue)
if (-not $psql) { $c = Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\psql.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
                  if ($c) { $psql = $c.FullName; $env:Path += ";" + (Split-Path $c.FullName) } else { throw "PostgreSQL (psql) not found." } } else { $psql = $psql.Source }

Say "Python environment"
# A virtual environment is optional: if it cannot be created the system Python is used.
$py = "python"
if (Test-Path .venv\Scripts\python.exe) { $py = ".\.venv\Scripts\python" } else { python -m venv .venv 2>$null; if (Test-Path .venv\Scripts\python.exe) { $py = ".\.venv\Scripts\python" } }
& $py -m pip install --quiet --upgrade pip
& $py -m pip install --quiet -r requirements.txt

Say "Configuration (.env)"
if (-not (Test-Path .env)) {
  $dbPass = RandomToken 18; $secret = RandomToken 36
  (Get-Content .env.example) -replace 'CHANGE_ME_DB_PASSWORD',$dbPass -replace '/factory_tantra',"/$DbName" -replace '//tantra:',"//${DbUser}:" -replace 'CHANGE_ME_IN_PRODUCTION',$secret | Set-Content .env -Encoding ascii
} else { Write-Host ".env already exists - keeping it" }
$url = (Select-String -Path .env -Pattern '^DATABASE_URL=(.*)$').Matches[0].Groups[1].Value
$dbPass = ([Uri]$url.Replace('postgresql+psycopg','postgresql')).UserInfo.Split(':')[1]

Say "PostgreSQL database (you will be asked for the 'postgres' superuser password)"
$exists = & $psql -U postgres -h localhost -tAc "SELECT 1 FROM pg_roles WHERE rolname='$DbUser'"
if (-not $exists) { & $psql -U postgres -h localhost -c "CREATE USER $DbUser WITH PASSWORD '$dbPass'" }
$exists = & $psql -U postgres -h localhost -tAc "SELECT 1 FROM pg_database WHERE datname='$DbName'"
if (-not $exists) { & $psql -U postgres -h localhost -c "CREATE DATABASE $DbName OWNER $DbUser" }

Say "Database migrations"
& $py -m alembic upgrade head

Say "Owner account (you will be prompted for a password)"
& $py -m scripts.create_owner --username $OwnerUser --full-name $OwnerName

if ($Service) {
  Say "Auto-start at boot + nightly backup"
  $dir = (Get-Location).Path
  $act = New-ScheduledTaskAction -Execute (Get-Command $py).Source -Argument "-m uvicorn app.main:app --host 0.0.0.0 --port $Port --proxy-headers" -WorkingDirectory $dir
  $trg = New-ScheduledTaskTrigger -AtStartup
  $set = New-ScheduledTaskSettingsSet -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
  Register-ScheduledTask -TaskName "FactoryTantraServer" -Action $act -Trigger $trg -Settings $set -User "SYSTEM" -RunLevel Highest -Force | Out-Null
  Start-ScheduledTask -TaskName "FactoryTantraServer"
  $bAct = New-ScheduledTaskAction -Execute (Get-Command $py).Source -Argument "-m scripts.backup" -WorkingDirectory $dir
  Register-ScheduledTask -TaskName "FactoryTantraBackup" -Action $bAct -Trigger (New-ScheduledTaskTrigger -Daily -At 2am) -User "SYSTEM" -RunLevel Highest -Force | Out-Null
}
Say "Done. Start: .\scripts\start.ps1   Health: .\scripts\health.ps1   Docs: http://<this-pc-ip>:$Port/docs"
Write-Host "Reminder: allow inbound TCP $Port in Windows Firewall only for your LAN/VPN, never the public internet."
