<#
 Factory Tantra server installer for Windows (PowerShell 5.1+, run as Administrator).
 Prerequisites: Python 3.10+ (python.org, tick "Add to PATH") and PostgreSQL 14+ (EnterpriseDB installer; remember the
 'postgres' superuser password). Then:
   powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1 -OwnerUser owner -OwnerName "Factory Owner"
 Optional: -Service installs auto-start at boot (Task Scheduler) and a nightly backup task.
 NOTE: written to be reviewed. Not run on Windows by its author; V3.0.1 fixes a failure seen on a real Windows PC (existing role + kept .env). It now asks for the postgres password once, resets the tantra role's password to the one in .env when the role already exists, and stops at the first failing step.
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

Say "PostgreSQL database"
if ($env:TANTRA_PG_PASSWORD) { $env:PGPASSWORD = $env:TANTRA_PG_PASSWORD }   # optional: non-interactive installs
else {
  $sec = Read-Host "Password of the PostgreSQL 'postgres' superuser (asked once)" -AsSecureString
  $env:PGPASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
}
function Psql([string]$sql, [switch]$Query) {
  # runs one statement as the 'postgres' superuser and STOPS the installer with a clear message if it fails
  if ($Query) { $r = & $psql -U postgres -h localhost -tAc $sql } else { $r = & $psql -U postgres -h localhost -v ON_ERROR_STOP=1 -c $sql }
  if ($LASTEXITCODE -ne 0) { throw "PostgreSQL refused the command (wrong 'postgres' password, or the server is not running on localhost:5432?)." }
  return $r
}
try {
  $exists = Psql "SELECT 1 FROM pg_roles WHERE rolname='$DbUser'" -Query
  if (-not $exists) { Psql "CREATE USER $DbUser WITH PASSWORD '$dbPass'" | Out-Null }
  else { Write-Host "Role '$DbUser' already exists - setting its password to the one in .env so both agree"; Psql "ALTER USER $DbUser WITH PASSWORD '$dbPass'" | Out-Null }
  $exists = Psql "SELECT 1 FROM pg_database WHERE datname='$DbName'" -Query
  if (-not $exists) { Psql "CREATE DATABASE $DbName OWNER $DbUser" | Out-Null } else { Write-Host "Database '$DbName' already exists - keeping it" }
} finally { Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue }

Say "Database migrations"
& $py -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "Database migrations failed (see the error above). The installer stopped; nothing else was changed." }

Say "Owner account"
& $py -c "import sys; from scripts.create_owner import owner_exists; sys.exit(0 if owner_exists() else 1)"
if ($LASTEXITCODE -eq 0) {
  Write-Host "An owner account already exists - not creating another one."
  Write-Host "  See the accounts:      $py -m scripts.list_users"
  Write-Host "  Forgot the password:   $py -m scripts.reset_password --username <owner username>"
} else {
  Write-Host "(you will be prompted for the owner's password)"
  & $py -m scripts.create_owner --username $OwnerUser --full-name $OwnerName
  if ($LASTEXITCODE -ne 0) { throw "Creating the owner account failed (see the error above)." }
}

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
Say "Done. Start: .\scripts\start.ps1 (or double-click start_server.bat in this folder)   Health: .\scripts\health.ps1   Docs: http://<this-pc-ip>:$Port/docs"
Write-Host "Reminder: allow inbound TCP $Port in Windows Firewall only for your LAN/VPN, never the public internet."
