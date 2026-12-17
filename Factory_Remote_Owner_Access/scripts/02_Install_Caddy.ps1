<#
 Installs the Caddy web server (HTTPS reverse proxy) into C:\FactoryTantra\caddy.
 Run in an ADMINISTRATOR PowerShell on the factory server:   .\02_Install_Caddy.ps1
 Downloads the official release from github.com and checks it against the checksum file published with the release.
 Offline? Download caddy_<version>_windows_amd64.zip and caddy_<version>_checksums.txt yourself, put both in this folder and run again.
#>
param([string]$Version = '2.8.4', [string]$Dir = 'C:\FactoryTantra\caddy')
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force $Dir, "$Dir\data", "$Dir\logs" | Out-Null
$zipName = "caddy_${Version}_windows_amd64.zip"
$sumName = "caddy_${Version}_checksums.txt"
$base = "https://github.com/caddyserver/caddy/releases/download/v$Version"
foreach ($f in $zipName, $sumName) {
  $local = Join-Path $PSScriptRoot $f
  if (-not (Test-Path $local)) { Write-Host "Downloading $f ..."; Invoke-WebRequest -Uri "$base/$f" -OutFile $local -UseBasicParsing }
}
$line = Select-String -Path (Join-Path $PSScriptRoot $sumName) -Pattern ([regex]::Escape($zipName)) | Select-Object -First 1
if (-not $line) { throw "Checksum for $zipName not found in $sumName" }
$expected = ($line.Line -split '\s+')[0].ToLower()
$actual = (Get-FileHash (Join-Path $PSScriptRoot $zipName) -Algorithm SHA512).Hash.ToLower()
if ($expected -ne $actual) { throw "Checksum mismatch - the download is damaged or has been tampered with. Delete $zipName and try again." }
Write-Host "Checksum OK"
Expand-Archive -Path (Join-Path $PSScriptRoot $zipName) -DestinationPath $Dir -Force
& "$Dir\caddy.exe" version
Write-Host "`nInstalled to $Dir. Next: copy config\Caddyfile.lan.example to $Dir\Caddyfile, edit the two marked lines, then run 03, 04 and 05."
