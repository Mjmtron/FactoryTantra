# Installation on Windows (factory server + owner PC)

Assumptions: Factory Tantra V3 server already runs on the factory computer (`http://<server-ip>:8000/docs` answers from a phone on the Wi-Fi).
Open **PowerShell as Administrator** where a step says so. Scripts are in `scripts\`. If PowerShell refuses to run scripts:
`Set-ExecutionPolicy -Scope Process Bypass` (only for that window).

## A. Decide
* VPN available (router with WireGuard, or WireGuard on the server)? -> **use the LAN/VPN path** (steps 1-7). Skip step 5's `-AllowInternet`.
* No VPN possible? -> internet path, after reading `docs/04_Security_Checklist.md`.

## B. On the factory server
1. `.\01_Check_Server.ps1` - read-only. Fix every [FAIL] (especially PostgreSQL listening beyond localhost).
2. `.\02_Install_Caddy.ps1` - downloads Caddy 2.8.4 into `C:\FactoryTantra\caddy` and checks its SHA-512 against the release's checksum file.
3. Copy `config\Caddyfile.lan.example` (or `.internet.example`) to `C:\FactoryTantra\caddy\Caddyfile` and edit the lines marked `>>>`
   (the name the owner will type, the allowed networks, your e-mail / DNS name for the internet file).
4. `.\03_Configure_Server_For_Proxy.ps1 -ServerDir D:\FactoryTantra\Factory_Server -PublicName factory.lan` - backs up `.env`, sets `WEB_REQUIRE_HTTPS`, `WEB_SESSION_HOURS`, `CORS_ORIGINS`, restarts the server.
5. `.\04_Create_Firewall_Rules.ps1 -VpnSubnet 10.8.0.0/24 [-DisableBroadRules]` (add `-AllowInternet` only for the internet path). Blocks 5432 and 3389, limits 8000.
6. `.\05_Install_Caddy_Task.ps1` - validates the Caddyfile, starts Caddy at every boot, starts it now.
7. `.\06_Verify_Remote_Access.ps1 -Url https://factory.lan [-Internet]` (or `python tools\verify_remote.py ...`). Everything must be [PASS].

## C. Name and certificate (LAN/VPN path)
* Make `factory.lan` resolve to the server's fixed LAN address: router DNS entry, or the owner PC's `C:\Windows\System32\drivers\etc\hosts` line `192.168.1.10  factory.lan`.
* Trust the certificate once on the owner PC: copy `C:\FactoryTantra\caddy\data\pki\authorities\local\root.crt` to the PC, double-click -> Install -> *Local Machine* (or *Current user*) -> *Trusted Root Certification Authorities*. Only this root, only on devices you own.

## D. Owner PC
1. Connect the VPN (docs/02_VPN_Setup.md) unless you are on the factory LAN.
2. `.\07_Create_Desktop_Shortcut.ps1 -Url https://factory.lan` -> desktop icon "Factory Tantra Owner".
3. Sign in with your normal owner account. Sessions end after 12 hours.

## E. Check from outside (important)
From a phone **on mobile data** (not the factory Wi-Fi): `http://<public-ip>:8000` and `<public-ip>:5432` must not answer. With the VPN off, `https://factory.lan` must not answer either (LAN path).

## F. Undo
`.\scripts\Uninstall_Remote_Access.ps1` removes the Caddy task and the firewall rules. The server and its data are not touched.
