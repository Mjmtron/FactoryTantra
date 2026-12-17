# Factory Tantra V3 - Remote Owner Access

Lets the owner use Factory Tantra from a desktop computer outside the factory, **without a second database and without
duplicating any business logic**. The desktop Owner Console is part of the factory server (`/owner-console/`); this package contains
a copy of it, the secure-access configuration, Windows setup scripts and a checker.

| Folder | Contents |
|---|---|
| `INSTALL_WINDOWS.md` | the step-by-step installation guide (start here) |
| `docs/` | access options, VPN (WireGuard), HTTPS proxy, security checklist, troubleshooting, optional RDP over VPN, console quick guide |
| `config/` | `Caddyfile.lan.example`, `Caddyfile.internet.example`, `server.env.remote.example`, WireGuard examples (no keys) |
| `scripts/` | `01`-`07` PowerShell scripts + `Uninstall_Remote_Access.ps1` |
| `tools/` | `verify_remote.py` (checks the HTTPS front door), `verify_console_matches_server.py` |
| `console/` | the Owner Console files (identical to the server's `app/web/owner`) + `CHECKSUMS.sha256` |
| `console_tests/` | the jsdom end-to-end test of the console |

## Three ways in (pick the safest that works for you)
1. **Factory LAN** - `http://<server-ip>:8000/owner-console/`. Nothing to install.
2. **VPN + HTTPS (recommended for remote)** - WireGuard into the factory network, then `https://factory.lan/owner-console/` through Caddy.
3. **Internet-facing HTTPS** - only if a VPN is impossible; Caddy publishes **only** the console routes (docs/04).

## Always true
PostgreSQL is never exposed; Remote Desktop is never exposed to the internet; there is no unauthenticated data endpoint; the owner signs in with the same account and
permissions as in the app; the browser holds only a short-lived token in memory (the refresh token is an HttpOnly cookie).

## What was tested / what was not
Tested with a real Caddy 2.8.4 in front of the real server: both example Caddyfiles validate and work; `verify_remote.py` passes (13 checks LAN config, 20 internet config);
the console passes 27 browser-simulation checks through the HTTPS proxy; the `.env` editing script was run under PowerShell 7.
**Not tested:** the PowerShell scripts on Windows (they were only parse-checked), Windows Firewall / Task Scheduler behaviour, WireGuard, a real internet connection,
real browsers. Read each script before running it; `01_Check_Server.ps1` changes nothing.
