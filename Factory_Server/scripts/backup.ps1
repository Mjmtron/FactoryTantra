# Verified backup now:  powershell -ExecutionPolicy Bypass -File .\scripts\backup.ps1            (optional:  -keep 30)
# Writes storage\backups\tantra_YYYYMMDD_HHMMSS.zip = PostgreSQL dump + uploaded files. The nightly task FactoryTantraBackup runs the same thing.
Set-Location (Split-Path -Parent $PSScriptRoot)
$py = if (Test-Path .\.venv\Scripts\python.exe) { ".\.venv\Scripts\python.exe" } else { "python" }
& $py -m scripts.backup @args
exit $LASTEXITCODE
