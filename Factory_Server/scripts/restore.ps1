# usage: .\scripts\restore.ps1 storage\backups\tantra_YYYYMMDD_HHMMSS.zip   (stop the server first)
param([Parameter(Mandatory=$true)][string]$Zip)
Set-Location (Split-Path -Parent $PSScriptRoot); .\.venv\Scripts\python -m scripts.restore $Zip --yes
