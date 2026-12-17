<#
 Updates an installed Factory Tantra server to a newer package WITHOUT touching your data, settings or Python environment.
   powershell -ExecutionPolicy Bypass -File .\scripts\update.ps1 -NewPackage "D:\Downloads\Factory_Tantra_V4.3_Server.zip"
   powershell -ExecutionPolicy Bypass -File .\scripts\update.ps1 -NewPackage "D:\Downloads\Factory_Server"      (an already unzipped folder)
 Steps (it stops at the first problem and tells you what to do):
   1. verified backup of the database + uploaded files            (skip only with -SkipBackup, not recommended)
   2. clean stop of the server
   3. copy the new program files over this folder. KEPT untouched: .env, .venv, storage\ (data, backups, logs), service_state.json
   4. pip install -r requirements.txt   (inside the same .venv)
   5. database migrations  (alembic upgrade head - additive, they never delete your records)
   6. start the server and wait until /health answers; print the version
 Rolling back: .\scripts\restore.ps1 <the backup zip printed in step 1> and copy the old program folder back (keep a copy before updating).
 NOT EXECUTED on Windows by its author: run it on the server and report anything that differs.
#>
param([Parameter(Mandatory = $true)][string]$NewPackage, [switch]$SkipBackup)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\_common.ps1"
Set-Location $script:AppRoot
$port = Get-Port
if (-not (Test-Path $NewPackage)) { throw "Package not found: $NewPackage" }

Say "1/6 Backup"
$py = Get-PythonExe
if ($SkipBackup) { Warn "backup skipped on request" }
else {
  & $py -m scripts.backup
  if ($LASTEXITCODE -ne 0) { throw "The backup failed, so the update was NOT started. Fix the backup first (nothing was changed)." }
  $bk = Get-ChildItem (Join-Path (Get-StorageDir) "backups") -Filter "tantra_*.zip" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
  Ok "backup: $($bk.FullName)"
}

Say "2/6 Stopping the server"
& "$PSScriptRoot\stop_server.ps1"

Say "3/6 Copying the new program files"
$work = $NewPackage
if ((Get-Item $NewPackage).PSIsContainer -eq $false) {
  $work = Join-Path $env:TEMP ("tantra_update_" + [Guid]::NewGuid().ToString("N").Substring(0, 8))
  Expand-Archive -Path $NewPackage -DestinationPath $work -Force
}
$run = Get-ChildItem -Path $work -Recurse -Filter run_server.py | Select-Object -First 1
if (-not $run) { throw "run_server.py was not found inside $NewPackage - this is not a Factory Tantra server package." }
$src = $run.Directory.FullName
Ok "new files: $src"
& robocopy.exe $src $script:AppRoot /E /XD ".venv" "storage" "__pycache__" ".pytest_cache" /XF ".env" "service_state.json" /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Copying the files failed (robocopy code $LASTEXITCODE). The old files may be partly replaced: restore the folder copy you made, then the backup." }
Ok "program files updated; .env, .venv and storage\ were left alone"

Say "4/6 Python packages"
& $py -m pip install --quiet --upgrade pip
& $py -m pip install --quiet -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "pip install failed. Read the message above; your data is untouched." }
Ok "packages installed"

Say "5/6 Database migrations"
& $py -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "The migration failed. Do NOT start the server. Restore the backup from step 1 (.\scripts\restore.ps1) and send storage\logs\ to the developer." }
Ok "database is at the newest revision"

Say "6/6 Starting the server"
& "$PSScriptRoot\start_server.ps1" -Wait 180
if ($LASTEXITCODE -ne 0) { throw "The server did not become healthy. See: .\scripts\server_status.ps1 and storage\logs\server.log" }
try { $s = Invoke-RestMethod -Uri "http://127.0.0.1:$port/status" -TimeoutSec 10; Ok "server answers - version $($s.version), database $($s.database)" } catch { Warn "could not read /status: $($_.Exception.Message)" }
Say "Update finished. Refresh the desktop window (Ctrl+F5) and update the Android app to the matching version."
if ($work -ne $NewPackage) { Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue }
