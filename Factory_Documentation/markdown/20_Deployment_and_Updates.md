# Deployment Guide

## Topology

![Architecture](architecture.png)

One factory computer runs PostgreSQL (localhost only), the API (uvicorn, port 8000) and the `storage/` folder. Phones reach it over the
factory Wi-Fi or a VPN. See `02_Server_Setup_Guide` (install), `03_Remote_Access_Guide` (network), `09_Backup_and_Recovery_Guide`.

## Sizing
A small workshop (tens of users, hundreds of components per order, thousands of production updates a day) is comfortable on any PC from the last
decade with 4 GB RAM. The server is a single process on purpose (in-memory WebSocket hub).

## Production checklist
- [ ] Fixed LAN IP for the server PC (router DHCP reservation).
- [ ] UPS or at least a "restore power policy: power on" BIOS setting so the PC and server come back after a power cut.
- [ ] `--service` / `-Service` used so the server starts at boot and restarts if it crashes.
- [ ] `.env` has a unique `SECRET_KEY` and database password (the installer generates them).
- [ ] Demo data not loaded (or demo users removed).
- [ ] Nightly backup running **and copied off the machine**.
- [ ] Firewall: port 8000 allowed from the private network only; **5432 closed**.
- [ ] Windows: disable sleep/hibernate for the server PC (Power options).
- [ ] Owner account created; employee accounts created per person (no shared logins - XP, audit and history depend on it).
- [ ] APK installed on phones; server address set; each person signed in once while online.

## Linux (systemd)
Installed by `install.sh --service` using `deploy/tantra.service`. Useful commands:
`sudo systemctl status tantra`, `sudo systemctl restart tantra`, `journalctl -u tantra -f`.

## Windows
`install.ps1 -Service` registers Scheduled Tasks `FactoryTantraServer` (at startup, restart on failure) and `FactoryTantraBackup` (02:00 daily).
Check: *Task Scheduler -> Task Scheduler Library*. (Not executed by the author - review the script before running it.)

## Docker
`docker compose up -d --build`; volumes `tantra_pgdata` and `tantra_storage` hold the data. Back up with
`docker compose exec api python -m scripts.backup` (the zip lands in the storage volume). Not executed by the author.

## Updating
1. `python -m scripts.backup`
2. Stop server; replace code; `pip install -r requirements.txt`; `alembic upgrade head`; start server; `/health`.
3. Rebuild and redistribute the APK only if the app changed. The server stays compatible with older app builds as long as API fields are only added (do not remove fields).

## HTTPS reverse proxy
See `03_Remote_Access_Guide` section 5 (Caddy). Forward WebSocket upgrades.

## Disaster plan (one page)
1. Server PC dies -> install on another PC -> restore latest backup -> same fixed IP (or update the app's server address).
2. Phones keep recording production offline meanwhile; it syncs when the server is back.
3. Disk corrupt, no backup -> data is gone. Hence: off-machine copies.
