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
| Reset a password | `python -m scripts.reset_password --username NAME` | same |
| Demo data (optional) | `python -m seed.sample_data` (password `Demo@12345`) | same |
| Regenerate API/ER docs | `python -m scripts.gen_docs docs/generated` | same |

API docs once running: `http://<server>:8000/docs`. Full manuals are in `Factory_Documentation.zip`.

## Layout
`app/api` (HTTP + permissions) -> `app/services` (business rules) -> `app/models` (SQLAlchemy) -> PostgreSQL.
`migrations/` Alembic. `scripts/` install/backup/restore/ops. `seed/` optional demo data. `deploy/` systemd unit. `tests/` 71 tests.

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
