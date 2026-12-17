# Restore a backup (REPLACES all current data):
#   powershell -ExecutionPolicy Bypass -File .\scripts\restore.ps1 storage\backups\tantra_YYYYMMDD_HHMMSS.zip
# Stop the server first (.\scripts\stop_server.ps1). A safety backup of the CURRENT data is written automatically before anything is replaced.
# Add -Force only in a script that has already asked the owner; interactively you must type RESTORE to continue.
param([Parameter(Mandatory = $true)][string]$Zip, [switch]$Force)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path $Zip)) { throw "Backup file not found: $Zip" }
if (-not $Force) {
  Write-Host "This will REPLACE the current database and uploaded files with the contents of:`n  $Zip" -ForegroundColor Yellow
  Write-Host "A safety backup of the current data is written first." -ForegroundColor Yellow
  $answer = Read-Host "Type RESTORE (capital letters) to continue, anything else cancels"
  if ($answer -cne "RESTORE") { Write-Host "Cancelled. Nothing was changed."; exit 1 }
}
$py = if (Test-Path .\.venv\Scripts\python.exe) { ".\.venv\Scripts\python.exe" } else { "python" }
& $py -m scripts.restore $Zip --yes
exit $LASTEXITCODE
