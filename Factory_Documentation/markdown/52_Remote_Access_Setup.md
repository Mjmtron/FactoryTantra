# Remote access setup (summary)

The complete guide, scripts and configs are in **Factory_Tantra_V3_Remote_Owner_Access.zip** (INSTALL_WINDOWS.md). Summary:

| Way in | Use when | Exposed to the internet? |
|---|---|---|
| Factory LAN, `http://<server-ip>:8000/owner-console/` | owner on site | no |
| **VPN (WireGuard)** + HTTPS | owner away from site (**recommended**) | only the VPN port |
| Caddy HTTPS proxy, internet-facing | you cannot use a VPN | HTTPS 443 only, and only the console routes pass |

Rules that never change: PostgreSQL stays on localhost and is blocked by the firewall; no public Remote Desktop (optional RDP only
inside the VPN); no unauthenticated endpoint is published; the mobile login (`/auth/login`) is **not** published on the
internet-facing proxy. Verified with a real Caddy proxy: console 200 with security headers, `/auth/login`, `/docs`, `/orders` ... 404 at the
proxy, wrong passwords refused and throttled, session cookie `HttpOnly; SameSite=Strict; Secure`.

Steps on the Windows server: `01_Check_Server.ps1` -> `02_Install_Caddy.ps1` -> edit `Caddyfile` -> `03_Configure_Server_For_Proxy.ps1`
-> `04_Create_Firewall_Rules.ps1` -> `05_Install_Caddy_Task.ps1` -> `06_Verify_Remote_Access.ps1`. **The PowerShell scripts were
syntax-checked and the `.env` editor was run on Linux, but none was executed on Windows** - run `01` first (it changes nothing)
and read each script before you run it.
