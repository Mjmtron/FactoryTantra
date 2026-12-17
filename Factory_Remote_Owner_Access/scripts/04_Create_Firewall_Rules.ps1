<#
 Creates Windows Firewall rules for remote owner access. Administrator PowerShell on the factory server.
   .\04_Create_Firewall_Rules.ps1 -VpnSubnet 10.8.0.0/24                 # LAN + VPN only (recommended)
   .\04_Create_Firewall_Rules.ps1 -VpnSubnet 10.8.0.0/24 -AllowInternet  # also let the internet reach HTTPS 443 (read the security checklist first)
 Rules (all inbound):
   Tantra API 8000   allow  only the factory LAN (+ VPN subnet)
   Tantra HTTPS 443  allow  LAN (+VPN)  - or any address with -AllowInternet
   Tantra BLOCK 5432 block  PostgreSQL from every other computer (the server itself is not affected)
   Tantra BLOCK 3389 block  Remote Desktop from the internet and the LAN (use the VPN + the browser console instead)
#>
param([string]$VpnSubnet = '', [switch]$AllowInternet, [switch]$DisableBroadRules)
$ErrorActionPreference = 'Stop'
$local = @('LocalSubnet'); if ($VpnSubnet) { $local += $VpnSubnet }
function NewRule($name, $action, $port, $remote) {
  Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue | Remove-NetFirewallRule
  New-NetFirewallRule -DisplayName $name -Direction Inbound -Action $action -Protocol TCP -LocalPort $port -RemoteAddress $remote -Profile Any | Out-Null
  Write-Host "  rule: $name  ($action, TCP $port, from $($remote -join ', '))"
}
$httpsFrom = if ($AllowInternet) { 'Any' } else { $local }
NewRule 'Tantra API 8000' Allow 8000 $local
NewRule 'Tantra HTTPS 443' Allow 443 $httpsFrom
NewRule 'Tantra HTTP 80 (certificate + redirect)' Allow 80 $httpsFrom
NewRule 'Tantra BLOCK 5432' Block 5432 'Any'
NewRule 'Tantra BLOCK 3389' Block 3389 'Any'

# Windows usually creates a broad "python.exe" allow rule the first time the server starts. Find those.
$broad = Get-NetFirewallRule -Direction Inbound -Enabled True -Action Allow | Where-Object { $_.DisplayName -match 'python' } | ForEach-Object {
  $af = $_ | Get-NetFirewallAddressFilter; if ($af.RemoteAddress -contains 'Any') { $_ } }
if ($broad) {
  Write-Host "`nBroad rules that allow python.exe from ANY address (they bypass the rules above):" -ForegroundColor Yellow
  $broad | ForEach-Object { Write-Host "   $($_.DisplayName)" }
  if ($DisableBroadRules) { $broad | Disable-NetFirewallRule; Write-Host "  -> disabled." -ForegroundColor Green } else { Write-Host "  Re-run with -DisableBroadRules to disable them." }
}
Write-Host "`nFinished. Verify from OUTSIDE the factory: https://<your-name>/owner-console/ must load; http://<public-ip>:8000 and port 5432 must NOT."
