# Security checklist (go through it before and after every change)

- [ ] PostgreSQL listens on localhost only; firewall blocks 5432 (`01_Check_Server.ps1`, `04_...`).
- [ ] No Remote Desktop (3389) reachable from the internet; if used at all, VPN only (docs/06).
- [ ] Port 8000 reachable only from the factory LAN and VPN subnets. Check the "python.exe" firewall rule Windows creates on first start (`-DisableBroadRules`).
- [ ] `WEB_REQUIRE_HTTPS=true` and `CORS_ORIGINS` is your exact https address (never `*`) when anything is reachable from outside.
- [ ] Internet path: use `Caddyfile.internet.example`; run `verify_remote.py https://<name> --internet --probe-ports 5432,8000` **from a computer outside the factory**; add your own address range to the allow-list if you can.
- [ ] Strong, unique owner password (the server enforces a minimum); change default passwords; one account per person.
- [ ] Watch the console's *Security* page (failed sign-ins, suspicious addresses). Accounts lock for 15 min after 5 wrong passwords; login is rate-limited.
- [ ] Windows and PostgreSQL updates installed; backups verified and stored on a second drive (Storage Guardian warns).
- [ ] Caddy updated when a new release appears (`02_Install_Caddy.ps1 -Version x.y.z`).
- [ ] Do not copy private keys, `.env` or database dumps into e-mail / chat.
Known gaps: no two-factor sign-in; no penetration test; IP restrictions live in the proxy / firewall, not in the application.
