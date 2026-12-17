# Factory Tantra - Server

FastAPI + PostgreSQL backend for the Factory Tantra factory management system. Runs on the factory computer; phones talk
to it over the factory Wi-Fi or a VPN. No cloud services, no subscriptions.

## Install (Linux, tested)
```bash
sudo apt install -y python3 python3-venv python3-pip postgresql postgresql-contrib curl
./scripts/install.sh --owner-user owner --owner-name "Your Name" --service
```
Windows: `scripts\install.ps1` (see the Server Setup Guide; not executed by the author). Docker: `docker compose up -d --build`.

## Day to day
| Task | Linux | Windows |
|---|---|---|
| Start / stop / restart | `scripts/start.sh` / `stop.sh` / `restart.sh` | `scripts\start.ps1` / `stop.ps1` / `restart.ps1` |
| Health | `scripts/health.sh` (exit 0/1), `GET /health` | `scripts\health.ps1` |
| Backup / restore | `python -m scripts.backup` / `python -m scripts.restore FILE.zip --yes` | `scripts\backup.ps1` / `restore.ps1` |
| List accounts / reset owner or admin password, rename | `python -m scripts.reset_account --list` / `--username owner --set-password [--new-username X --full-name "Y"]` | same |
| Demo data (optional) | `python -m seed.sample_data` (password `Demo@12345`) | same |
| Regenerate API/ER docs | `python -m scripts.gen_docs docs/generated` | same |

V3.0 (Drawing Vault, role workspaces, Storage Guardian, desktop Owner Console): see `CHANGELOG_V3.0.md` and guides 42-60; upgrade with `python -m scripts.upgrade_rehearsal` first (guide 59). Migrations 0011-0014.

V2.3 (Adaptive Workforce Intelligence): see `CHANGELOG_V2.3.md` and guides 34-41. Upgrade from V2.2: back up, replace files, restart (migrations 0009-0010 run automatically).

API docs once running: `http://<server>:8000/docs`. Full manuals are in `Factory_Documentation.zip`.

## Layout
`app/api` (HTTP + permissions) -> `app/services` (business rules) -> `app/models` (SQLAlchemy) -> PostgreSQL.
`migrations/` Alembic. `scripts/` install/backup/restore/ops. `seed/` optional demo data. `deploy/` systemd unit. `tests/` 163 tests.

## Tests
Create a test database (never your real one) and run:
```bash
sudo -u postgres psql -c "CREATE DATABASE factory_tantra_test OWNER tantra;"
export TEST_DATABASE_URL=postgresql+psycopg://tantra:PASSWORD@localhost:5432/factory_tantra_test
python -m pytest -q
```
The tests build the schema from the real migrations, so they also validate them.

## Key guarantees (all covered by tests)
- Stock totals change only through a server-validated, **immutable** ledger; no overselling under concurrency; DB triggers forbid editing ledger rows.
- Production updates are validated (assignment, dependencies, overproduction, machine faults) and idempotent (`client_op_id`).
- Deactivating an employee ends their access immediately.
- Realtime events are sent only after the database commit.

## Staff, job titles and automatic assignment (new)
Owner/admin can edit names/usernames/job titles/passwords, add/deactivate/remove employees, give bonus XP, create job titles linked to stages, run
**automatic job assignment** (least busy first, lowest XP breaks ties, manual override always possible) and **bulk-update orders from Excel**
(`GET /import/export`, `POST /import/orders/update`). Each employee has a full profile (`GET /users/{id}/profile`). See the documentation package
(`15_Server_Operations_Guide`, `16_Employee_Management_and_Auto_Assignment`).


## Quick start (no virtual environment needed)
Install Python 3.10+ (3.12 recommended) and PostgreSQL, then:
- Windows: double-click `start_server.bat`  |  Linux / macOS: `./start_server.sh`  |  anywhere: `python run_server.py`

The first start installs the packages, creates `.env`, the database user and the database (asks for the PostgreSQL administrator password once), applies the migrations,
asks you to create the owner account and starts the server. `python run_server.py --check` only diagnoses. Run the tests with `pip install -r requirements-dev.txt` then `python -m pytest -q`.

## V2.2 (see CHANGELOG_V2.2.md)
Message delete / edit / unsend; remove orders, departments, machines and stock; default tasks drive auto-assignment; no XP for the owner, XP for admin work; weekly database clean-up. After updating: back up, `alembic upgrade head`, restart.

## V2.1 (see CHANGELOG_V2.1.md and the documentation ZIP)
Three roles (owner / admin / employee); employee preferences, availability and self-claiming of tasks; sheet inventory by material, grade, thickness and size with
department issue / return / adjustments; Excel synchronisation with preview, approval and revision history; process templates; order tree and dashboard; QR codes;
PDF drawing pages; System Health; new reports. After updating from V1: back up, `pip install -r requirements.txt`, `alembic upgrade head`, restart.
