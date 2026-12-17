# Server Setup Guide (includes the Database Guide)

> **V3.0:** this guide still applies. Differences for V3 (upgrade rehearsal, new settings, HTTPS option, what to run first on the Flutter project) are in guides 59 and 60.

The server runs on the factory computer. It needs: **Python 3.10+**, **PostgreSQL 14+** (tested with 16), and a
fixed address on your network. PostgreSQL is only used from the same computer - never expose it to the internet.

## 0. The easy way (recommended): `run_server` - works with plain Python, no virtual environment

You need only **Python 3.10+** (3.12 recommended) and **PostgreSQL** installed. Then, from the extracted `Factory_Server` folder:

| System | Command |
|---|---|
| Windows | double-click **`start_server.bat`** (or in a terminal: `py -3 run_server.py`) |
| Linux / macOS | `./start_server.sh` (or `python3 run_server.py`) |

The first start does everything that is missing, and tells you what it is doing; later starts just start the server:
1. installs the Python packages (`pip`; on Ubuntu it retries with `--break-system-packages` when Python is "externally managed"; if the tested versions cannot be installed it falls back to `requirements-flex.txt`),
2. creates `.env` with a random secret key and database password,
3. connects to PostgreSQL and **creates the database user and database** if they do not exist (it asks once for the PostgreSQL administrator password - the one chosen when PostgreSQL was installed; unattended: `--admin-url postgresql://postgres:PASSWORD@localhost:5432/postgres`),
4. applies the migrations (an existing database is backed up first when `pg_dump` is available; data is kept),
5. asks you to create the **owner account** (username, name, password),
6. starts the server and prints the address for the phone app, e.g. `http://192.168.1.20:8000`.

Useful options: `--check` (diagnose only, starts nothing), `--port 8001`, `--no-install`, `--no-backup`, `--owner-user`, `--owner-name`.
Unattended: set `TANTRA_ADMIN_URL`, `TANTRA_OWNER_USER`, `TANTRA_OWNER_NAME`, `TANTRA_OWNER_PASSWORD`.
Keep the window open while people use the app. To run it in the background / at boot use the service options in section 1 (`scripts/start.sh`, `scripts/install.sh --service`, `scripts\install.ps1`); they also work without a venv now.
**Windows:** if phones cannot connect, allow the port once in the firewall (as Administrator): `netsh advfirewall firewall add rule name="Factory Tantra" dir=in action=allow protocol=TCP localport=8000`.
If something fails, the message says what to do; see `25_Troubleshooting_Guide`.

**Verified** (Linux, system Python, no venv, fresh extraction of the ZIP): clean machine with only PostgreSQL (user, database, `.env`, migrations, owner created, login works); second start; wrong database password repaired; port in use; missing database without administrator access (prints the SQL to run);
upgrade of an old revision-0003 database containing a supervisor (backup made, supervisor became employee with XP kept); `scripts/start.sh` / health / stop without venv. **Not run:** Windows (`start_server.bat`, `.ps1` scripts), macOS.

## 1. Other ways to install (services, Docker, manual)

| Method | Best for | Tested? |
|---|---|---|
| Linux script `scripts/install.sh` | Ubuntu/Debian machine, also installs a service | Yes at V1; V2.1 changes (system-Python fallback) only syntax-checked |
| Windows script `scripts/install.ps1` | Windows PC | Not executed by the author - review it, then run as Administrator |
| Docker Compose | If you already use Docker | Not executed by the author |
| Manual steps (below) | Any OS, or when a script fails | Steps are what the Linux script does |

## 2. Linux (Ubuntu/Debian)

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip postgresql postgresql-contrib curl
unzip Factory_Server.zip && cd Factory_Server
./scripts/install.sh --owner-user owner --owner-name "Your Name" --service
```
`--service` also installs auto-start at boot (systemd) and a nightly 02:00 backup (cron). Without it use
`./scripts/start.sh`, `./scripts/stop.sh`, `./scripts/restart.sh`, `./scripts/health.sh`.

The installer: creates a Python virtual environment and installs `requirements.txt`; writes `.env` with a **random**
database password and secret key (file permission 600); creates the PostgreSQL user and database; applies migrations;
creates the owner account (asks for a password, minimum 8 characters).

## 3. Windows

1. Install **Python 3.10+** from python.org (tick *Add python.exe to PATH*).
2. Install **PostgreSQL** from the EnterpriseDB installer (remember the `postgres` superuser password; keep port 5432).
3. Extract `Factory_Server.zip`, open **PowerShell as Administrator** in that folder:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1 -OwnerUser owner -OwnerName "Your Name" -Service
   ```
   `-Service` registers a Task Scheduler job that starts the server at boot (and restarts it if it stops) and a nightly backup.
4. Allow the port in Windows Firewall **for your private network only**:
   `New-NetFirewallRule -DisplayName "Factory Tantra" -Direction Inbound -Protocol TCP -LocalPort 8000 -Profile Private -Action Allow`
5. Start/stop/health: `.\scripts\start.ps1`, `.\scripts\stop.ps1`, `.\scripts\restart.ps1`, `.\scripts\health.ps1`.

If the script fails, use the manual steps in section 5; they are the same operations.

## 4. Docker Compose (optional)

```bash
cp .env.example .env     # then set DB_PASSWORD and SECRET_KEY (one line each) in .env
docker compose up -d --build
docker compose exec api python -m scripts.create_owner --username owner --full-name "Your Name"
```
The `db` container is **not** published to the host; only the API port (default 8000) is.

## 5. Manual installation (what the scripts do)

```bash
python3 -m venv .venv && . .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                  # edit: DATABASE_URL, SECRET_KEY
# PostgreSQL (as the postgres superuser):
#   CREATE USER tantra WITH PASSWORD 'choose-a-strong-one';
#   CREATE DATABASE factory_tantra OWNER tantra;
alembic upgrade head                                  # creates every table
python -m scripts.create_owner --username owner --full-name "Your Name"
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
Generate a secret key: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

## 6. Connect the phones

1. Give the computer a **fixed LAN address** (router: *DHCP reservation* for the PC's MAC address, or a static IP in
   the PC's network settings), e.g. `192.168.1.50`.
2. Phones on the same Wi-Fi use `http://192.168.1.50:8000` in the app's first screen.
3. Away from the factory: see `03_Remote_Access_Guide`.

## 7. Configuration (`.env`)

| Setting | Meaning |
|---|---|
| `DATABASE_URL` | `postgresql+psycopg://user:password@localhost:5432/dbname` |
| `SECRET_KEY` | Signs login tokens. Changing it logs everyone out. Keep secret. |
| `ACCESS_TOKEN_MINUTES` / `REFRESH_TOKEN_DAYS` | Token lifetimes (30 min / 14 days) |
| `BCRYPT_ROUNDS` | Password hashing cost (default 12; do not lower in production) |
| `STORAGE_DIR` | Where uploaded drawings and backups live (default `storage`) |
| `MAX_UPLOAD_MB`, `ALLOWED_UPLOAD_EXT` | Upload limits |
| `RATE_LIMIT_LOGIN`, `RATE_LIMIT_DEFAULT` | e.g. `10/minute`, `300/minute` per client address |
| `CORS_ORIGINS` | `*` is fine for the mobile app |

## 8. Database guide

- **Engine:** PostgreSQL. **ORM:** SQLAlchemy. **Migrations:** Alembic (`migrations/versions/`).
- **Schema:** see `er_diagram.png` (generated from the code). 41 tables.
- **Ledgers cannot be edited:** `inventory_transactions`, `production_logs` and `workflow_history` have a database trigger
  that rejects UPDATE and DELETE. Corrections are made by adding new rows.
- **Integrity:** foreign keys, CHECK constraints (no negative stock, reserved <= on hand, quantities >= 0), unique keys for
  order numbers and idempotency keys.
- **Apply new migrations after an update:** `alembic upgrade head`. Check the current version: `alembic current`.
- **Look inside:** `psql -h localhost -U tantra factory_tantra` then `\dt`, `SELECT ...`. Never edit stock tables by hand;
  the totals are protected by constraints and the ledger.

## 9. Health and monitoring

`GET /health` returns `{"status":"ok"}` when the server and database respond. `scripts/health.sh` exits 0/1 for cron:
`*/5 * * * * /path/Factory_Server/scripts/health.sh || /path/Factory_Server/scripts/restart.sh`.
Logs: `storage/logs/server.log` (script start) or `journalctl -u tantra` (systemd).

## 10. Updating the server

Stop it, back up (`python -m scripts.backup`), replace the code, `pip install -r requirements.txt`,
`alembic upgrade head`, start it.


## V2.1 notes
- New Python packages (installed by `run_server.py` or `pip install -r requirements.txt`; tests need `requirements-dev.txt`): `xlrd` (reads .xls), `segno` (QR codes), `pymupdf` (renders PDF drawing pages), `xlwt` (tests only).
- After updating from V1: **back up**, replace the code, `pip install -r requirements.txt`, `alembic upgrade head` (migrations 0004-0007), restart,
  open `http://<server>:8000/health`, sign in as owner and open System health. Supervisor accounts are now employees.
- **Verification status:** the Linux installer was verified at V1 on a clean directory; it was **not re-run for V2.1**. The server itself was
  tested from a fresh extraction of the ZIP (163 tests). Windows `.ps1` scripts and Docker Compose have never been run.
- Also set realistic `std_minutes_per_piece` per process after installing (used for workload ranking and the bottleneck report).


## V2.3
Installation is unchanged (Python 3.12, PostgreSQL 16, `start_server.bat` / `./start_server.sh`; Windows steps are in section 0 of this guide). No new Python packages and no new services. For an existing installation follow guide 41. Windows scripts were not run in the build environment.
