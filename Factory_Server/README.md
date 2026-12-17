# Factory Tantra: Server V4.0

FastAPI + PostgreSQL backend, the desktop web application (React build, already included) and the Windows start-up scripts. Runs on the
factory computer; phones and browsers reach it over the factory network or Tailscale. No cloud services, no subscriptions.
**Full documentation: `Factory_Tantra_V4.0_Documentation.zip`** (start with `README.md` and `01_Getting_Started/Start_Here.md`). The same guides are inside the app (Help).

## Install on the factory computer (Windows 11)
1. Install Python 3.12 **for all users**, PostgreSQL 16, Tailscale.
2. Extract this ZIP to a permanent folder, open PowerShell **as Administrator** there:
   `powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1 -OwnerUser owner -OwnerName "Factory Owner" -Service`
3. Open `http://localhost:8000/desktop/`.
The Windows scripts were **not executed by their author**: follow `Installation_Guide_Windows.md` and its test list. Linux/macOS: `./scripts/install.sh --owner-user owner --owner-name "Your Name" --service` (V3.1 installer, systemd unit in `deploy/`), or run `python3 run_server.py`.

## Upgrade from V3.1
Back up (`python -m scripts.backup`), stop the server, extract V4.0 to a new folder, copy `.env` and `storage\` over, `pip install -r requirements.txt`, `alembic upgrade head` (schema 0016 -> 0017, additive), run `scripts\install_service.ps1`, start. Details: `05_Maintenance/Update_and_Upgrade.md`.

## Day to day (Windows)
| Task | Command |
|---|---|
| Start / stop / restart | `scripts\start_server.ps1` / `stop_server.ps1` / `restart_server.ps1` |
| Status / health | `scripts\server_status.ps1` / `health_check.ps1` (exit code 0 = healthy); public `GET /status` |
| Install / remove start-up at boot | `scripts\install_service.ps1` / `uninstall_service.ps1` (Administrator) |
| Backup / restore | `python -m scripts.backup` / `python -m scripts.restore FILE.zip --yes` (server stopped) |
| Accounts | `python -m scripts.reset_account --list` / `--username owner --set-password` |
| Demo data (optional) | `python -m seed.sample_data` (password `Demo@12345`) |
Everything else: Developer Console in the app (health, errors, database, network, backups, restart).

## Layout
`app/api` (HTTP + permissions) -> `app/services` (rules) -> `app/models` -> PostgreSQL. `app/help/content` shared Help Centre JSON. `app/web/desktop` desktop build; `app/web/owner` previous Owner Console. `migrations/` Alembic (head 0017). `scripts/` operations and Windows scripts (`service_runner.py` is the supervisor behind the start-up task). `tools/` help/doc generators. `tests/` 481 tests.

## Configuration
`.env` (created by the installer); every setting is listed in `Environment_Variables.md`. Set `DRAWING_ALLOWED_ROOTS` to enable the drawing folder browser.

## Tests
```bash
sudo -u postgres psql -c "CREATE DATABASE factory_tantra_test OWNER tantra;"
export TEST_DATABASE_URL=postgresql+psycopg://tantra:PASSWORD@localhost:5432/factory_tantra_test
pip install -r requirements-dev.txt && python -m pytest -q tests     # about 6 minutes; builds the schema from the real migrations
```
Last run: 479 passed, 2 skipped, 0 failed. Docker (`docker-compose.yml`) is unchanged from V3.1 and was not re-tested.
