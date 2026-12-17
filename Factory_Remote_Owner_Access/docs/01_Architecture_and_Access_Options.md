# Architecture and access options

```
 Owner PC (browser) --VPN or LAN--> [Windows Firewall] --> Caddy :443 (HTTPS) --> 127.0.0.1:8000 FastAPI --> PostgreSQL 127.0.0.1:5432
 Phones on factory Wi-Fi ----------------------------------------------> :8000 (LAN/VPN subnets only)
```
* **Same server, same database, same code.** The console is static files served by the server; it calls the server's own API. There is no second copy of any rule or data.
* **Why a proxy at all:** TLS (encryption), certificates, a single hardened front door, optional source-address limits, and - for the internet path - the ability to publish only the console routes. The Python server stays on the LAN side.
* **What the proxy forwards:** LAN/VPN config: everything (so the phone app could also use HTTPS). Internet config: `/owner-console/*`, `/auth/web/*`, `/owner/*`, `/storage/*`, `/health` only.
* **Browser-based access vs Remote Desktop:** the console is application access (the browser never sees the server's desktop or files). Operating-system Remote Desktop is a different thing and is **blocked** by `04_Create_Firewall_Rules.ps1`; see docs/06 if you insist, VPN only.
