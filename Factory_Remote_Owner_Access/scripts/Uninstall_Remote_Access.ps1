<# Removes the Caddy task and the Factory Tantra firewall rules (does NOT touch the server, database or data). Administrator PowerShell. #>
Unregister-ScheduledTask -TaskName 'FactoryTantraCaddy' -Confirm:$false -ErrorAction SilentlyContinue
Stop-Process -Name caddy -Force -ErrorAction SilentlyContinue
foreach ($n in 'Tantra API 8000', 'Tantra HTTPS 443', 'Tantra HTTP 80 (certificate + redirect)', 'Tantra BLOCK 5432', 'Tantra BLOCK 3389') { Get-NetFirewallRule -DisplayName $n -ErrorAction SilentlyContinue | Remove-NetFirewallRule }
Write-Host "Remote access removed. The server keeps working on the LAN (http://<server-ip>:8000)."
