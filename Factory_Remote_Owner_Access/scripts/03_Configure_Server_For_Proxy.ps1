<#
 Prepares the Factory Tantra server's .env for HTTPS access (backs the file up first, changes only three keys, restarts the server).
 Administrator PowerShell:  .\03_Configure_Server_For_Proxy.ps1 -ServerDir D:\FactoryTantra\Factory_Server -PublicName factory.lan
#>
param([Parameter(Mandatory)][string]$ServerDir, [Parameter(Mandatory)][string]$PublicName, [switch]$NoRestart)
$ErrorActionPreference = 'Stop'
$envFile = Join-Path $ServerDir '.env'
if (-not (Test-Path $envFile)) { throw ".env not found in $ServerDir" }
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
Copy-Item $envFile "$envFile.bak_$stamp"
Write-Host "Backup: $envFile.bak_$stamp"
$want = [ordered]@{ WEB_REQUIRE_HTTPS = 'true'; WEB_SESSION_HOURS = '12'; CORS_ORIGINS = "https://$PublicName" }
$lines = [System.Collections.Generic.List[string]](Get-Content $envFile)
foreach ($k in $want.Keys) {
  $idx = -1
  for ($i = 0; $i -lt $lines.Count; $i++) { if ($lines[$i] -match "^\s*$k\s*=") { $idx = $i; break } }
  if ($idx -ge 0) { $lines[$idx] = "$k=$($want[$k])" } else { $lines.Add("$k=$($want[$k])") }
}
Set-Content -Path $envFile -Value $lines -Encoding UTF8
Write-Host "Updated: $($want.Keys -join ', ')   (no secrets were touched)"
if (-not $NoRestart) { & (Join-Path $ServerDir 'scripts\restart.ps1') }
Write-Host "Done. Mobile apps on the LAN keep using http://<server-ip>:8000 as before."
