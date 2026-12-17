# Factory Tantra - Server Operations Guide

Commands and instructions for running, understanding and recovering the factory server. Written for someone with basic
computer knowledge. Every command here exists in the delivered files; commands marked **(Windows)** or **(Linux)** differ by system.

**Where to type commands:** open a terminal **in the `Factory_Server` folder** (Linux: *Terminal*; Windows: *PowerShell*
as Administrator). Linux commands assume the Python environment is active: `. .venv/bin/activate`. On Windows replace
`python` with `.\.venv\Scripts\python` (or run `.venv\Scripts\activate` first).

---

## Part 1 - Understanding the server

### 1.1 What is running and where

| Piece | What it does | Where it lives |
|---|---|---|
| **API server** (FastAPI, run by uvicorn) | Receives every request from the phones, checks permissions, applies the business rules, talks to the database. Port **8000**. | `app/` folder; started by `scripts/start.sh` / service |
| **PostgreSQL database** | Stores everything: users, orders, stock, production history. Only the server talks to it (port 5432, this computer only). | PostgreSQL's own data folder |
| **File storage** | Uploaded drawings and attachments, backups, logs. | `storage/attachments`, `storage/backups`, `storage/logs` |
| **Configuration** | Database address/password, secret key, limits. | `.env` (secret - never share) |
| **Scheduled jobs** | Nightly backup; hourly deadline alerts (inside the server). | cron / Task Scheduler |

The phones never see the database or its password. The **server is the single source of truth**: stock totals, production totals and
permissions are decided on the server, never on a phone.

### 1.2 What happens when a phone does something
1. Phone sends a request with the user's login token.
2. Server checks the token is valid, the session is not revoked and the account is active.
3. Server checks the user's **permissions** (and, for tasks, that the task is theirs).
4. Server applies the rules inside **one database transaction** (all or nothing).
5. Only after the save succeeds, the server pushes live updates to connected phones (WebSocket) and stores notifications.

### 1.3 Important behaviours to know
- **Stock changes are a ledger.** Every add/remove/reserve is a permanent row; totals cannot be edited directly. The database refuses edits and deletes of ledger rows.
- **Production updates are idempotent.** Each phone update carries a unique key; if a phone resends after a lost connection the server answers "duplicate" instead of counting twice.
- **Deactivating** an employee ends all their sessions at once and returns their unfinished tasks to the pool. **Deleting** is only possible for accounts that never did anything.
- **Roles are data.** What each role may do is stored in the database and can be changed by the owner.
- **Manufacturing stages are data** (Settings -> Manufacturing stages), not code.
- **Automatic assignment** picks, among active employees whose *job title* (or department) is linked to the stage, the one with the **fewest open tasks**; if tied, the **lowest XP**.
- **Migrations are not automatic.** After updating the server code run `alembic upgrade head` (Part 4).
- Default roles are created at first start. Later changes the owner makes to roles are **never overwritten** by updates.

### 1.4 Folders you will use

```
Factory_Server/
  .env                  secrets and settings (edit carefully)
  app/                  the server code
  migrations/           database structure changes (Alembic)
  scripts/              everything in this guide (install, backup, restore, reset_account ...)
  seed/                 optional demo data
  storage/backups/      backup zips            storage/logs/   server log
  storage/attachments/  uploaded drawings
```

---

## Part 2 - Daily operation commands

### 2.1 Start, stop, restart, check

| Task | Linux | Windows |
|---|---|---|
| Start | `./scripts/start.sh` | `.\scripts\start.ps1` |
| Stop | `./scripts/stop.sh` | `.\scripts\stop.ps1` |
| Restart | `./scripts/restart.sh` | `.\scripts\restart.ps1` |
| Is it healthy? (prints OK/UNHEALTHY) | `./scripts/health.sh` | `.\scripts\health.ps1` |
| Check in a browser | `http://localhost:8000/health` should show `{"status":"ok"}` | same |
| Interactive API page | `http://<server-ip>:8000/docs` | same |

If the server was installed as a **service** (installer option `--service` / `-Service`):

| Task | Linux (systemd) | Windows (Task Scheduler) |
|---|---|---|
| Status | `sudo systemctl status tantra` | `Get-ScheduledTask -TaskName FactoryTantraServer` |
| Start | `sudo systemctl start tantra` | `Start-ScheduledTask -TaskName FactoryTantraServer` |
| Stop | `sudo systemctl stop tantra` | `Stop-ScheduledTask -TaskName FactoryTantraServer` |
| Restart | `sudo systemctl restart tantra` | stop, then start |
| Starts at boot? | `sudo systemctl is-enabled tantra` | the task trigger is "At startup" |

### 2.2 Logs

| | Linux | Windows |
|---|---|---|
| Live log (service) | `journalctl -u tantra -f` | - |
| Log file (script start) | `tail -n 50 storage/logs/server.log` | `Get-Content storage\logs\server.err.log -Tail 50` |

### 2.3 Find the server's address and check the port

| | Linux | Windows |
|---|---|---|
| This computer's IP | `hostname -I` | `ipconfig` (look for *IPv4 Address*) |
| Who uses port 8000 | `sudo lsof -i :8000` | `netstat -ano \| findstr :8000` |
| Phones use | `http://<that-ip>:8000` | same |

### 2.4 Keep the server healthy automatically (optional)
Linux cron (checks every 5 minutes, restarts if unhealthy): `*/5 * * * * /path/Factory_Server/scripts/health.sh || /path/Factory_Server/scripts/restart.sh`

---

## Part 3 - Backup and restore

| Task | Command |
|---|---|
| Backup now (keeps newest 14) | `python -m scripts.backup` |
| Keep more / choose folder | `python -m scripts.backup --keep 30 --out /mnt/usb/backups` |
| Backup (Windows shortcut) | `.\scripts\backup.ps1` |
| List backups | Linux `ls -lh storage/backups` / Windows `dir storage\backups` |
| Restore (**stop the server first**) | `python -m scripts.restore storage/backups/tantra_YYYYMMDD_HHMMSS.zip --yes` |
| Restore (Windows shortcut) | `.\scripts\restore.ps1 storage\backups\tantra_YYYYMMDD_HHMMSS.zip` |

A restore replaces **all** current data. It first saves the current state as `tantra_prerestore_*.zip`, runs inside one transaction
(if it fails nothing changes) and refuses to run without `--yes`. **Copy backups off this computer regularly** (USB drive / another PC).

---

## Part 4 - Updating the server

1. `python -m scripts.backup`
2. Stop the server.
3. Replace the code files with the new version (keep your `.env` and `storage/`).
4. `pip install -r requirements.txt`
5. `alembic upgrade head` (applies new database structure; `alembic current` shows the version, currently `0003`).
6. Start the server and check `./scripts/health.sh`.

---

## Part 5 - Accounts: resetting the owner or administrator name and password

Use this when the owner or an administrator **forgot the password, is locked out, or the account must be renamed**. The script talks to the
database directly, so it works even if nobody can sign in. Run it **on the factory computer**.

### 5.1 See the accounts first
```
python -m scripts.reset_account --list
```
Shows username, role, active/deactivated and whether the account is locked. Example:
```
owner                owner        active                      Factory Owner
admin1               admin        active                      Anita Admin
```

### 5.2 Reset the password (prompts, so it is not stored in shell history)
```
python -m scripts.reset_account --username owner --set-password
```
You are asked for the new password (minimum 8 characters). The script then: sets the password, **unlocks** the account, **ends all its
sessions** and forces the person to choose their own password at the next sign-in.

### 5.3 Change the name and/or username
```
python -m scripts.reset_account --username owner --full-name "Ravi Kumar"
python -m scripts.reset_account --username owner --new-username ravi
python -m scripts.reset_account --username owner --new-username ravi --full-name "Ravi Kumar" --set-password
```
Rules: the new username must be at least 3 characters and not already used. After renaming, the person signs in with the **new** username.
Use `--password "..."` instead of `--set-password` only for automation (the password is visible in shell history).

### 5.4 Same commands on each system

| System | Command prefix |
|---|---|
| Linux | `. .venv/bin/activate` then `python -m scripts.reset_account ...` |
| Windows | `.\.venv\Scripts\python -m scripts.reset_account ...` |
| Docker | `docker compose exec api python -m scripts.reset_account ...` |

### 5.5 Other ways (when someone can still sign in)
- **Owner changes an employee or administrator:** app -> **Team** -> tap the person -> **EDIT** (name, username, job title, role) / **PASSWORD**.
- **Anyone changes their own name/phone:** the app sends `PATCH /auth/me`; **own password:** `POST /auth/change-password`.
- An **administrator can edit employees** but never another administrator or the owner (rank rule). Only the owner can change an administrator.
- If a person is locked after 5 wrong passwords, the lock ends after 15 minutes, or reset their password as above (which unlocks immediately).

### 5.6 Older single-purpose script
`python -m scripts.reset_password --username NAME` still works (password only). Prefer `reset_account`.

### 5.7 If the script says...
| Message | Meaning / fix |
|---|---|
| `No such user: xyz. Use --list` | Wrong username - run `--list` and copy the exact name |
| `Username 'abc' is already taken` | Choose another new username |
| `Password must be at least 8 characters` | Use a longer password |
| `Nothing to change` | Give at least one of `--new-username`, `--full-name`, `--set-password` |
| Database connection error | PostgreSQL is not running or `.env` is wrong - see the Troubleshooting Guide |

---

## Part 6 - Managing people, job titles and automatic assignment (from the app or API)

The app screens are described in `16_Employee_Management_and_Auto_Assignment`. The same actions as API calls (get a token first with
`POST /auth/login`; replace `TOKEN` and ids):

| Task | API call |
|---|---|
| Create employee | `POST /users` `{"username":"..","password":"..","full_name":"..","role":"employee","job_title_id":1}` |
| Rename / change username / job title / phone | `PATCH /users/{id}` `{"full_name":"..","username":"..","job_title_id":2}` |
| Reset an employee's password | `PATCH /users/{id}` `{"password":"NewTemp#123"}` (their sessions end; they must change it) |
| Deactivate / reactivate | `POST /users/{id}/deactivate` / `POST /users/{id}/reactivate` |
| Remove permanently (never-used accounts only) | `DELETE /users/{id}` |
| Bonus credits | `POST /users/{id}/award-xp` `{"xp":100,"reason":"Excellent quality this week"}` |
| Full employee profile data | `GET /users/{id}/profile` |
| Job titles | `GET/POST /job-titles`, `PATCH/DELETE /job-titles/{id}` (`process_ids` links stages) |
| Who is eligible / how busy | `GET /employees/workload?process_id=N` |
| Preview automatic assignment | `POST /tasks/auto-assign` `{"dry_run":true}` |
| Run automatic assignment | `POST /tasks/auto-assign` `{}` (optionally `order_id`, `process_id`, `task_ids`) |
| Switch "assign new tasks automatically" | `PUT /settings/auto-assign` `{"enabled":true}` |
| Move a task by hand | `POST /tasks/{id}/assign` `{"assignee_id":5,"machine_id":null}` |

Example with curl:
```
TOKEN=$(curl -s -X POST http://localhost:8000/auth/login -H 'Content-Type: application/json' \
        -d '{"username":"owner","password":"..."}' | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
curl -X POST http://localhost:8000/tasks/auto-assign -H "Authorization: Bearer $TOKEN" \
     -H 'Content-Type: application/json' -d '{"dry_run":true}'
```

### Excel bulk updates
1. App -> **Orders** -> table icon -> **Download orders as Excel** (columns include `component_id`).
2. Edit cells (quantity, delivery date, priority, material, sizes; add rows for new components). **Blank cells mean "leave unchanged".**
3. Same menu -> **Update orders from Excel** -> the app shows every problem (nothing is saved), or a preview of exactly what will change -> **APPLY**.
API: `GET /import/export`, `POST /import/orders/update` (multipart `file`, `dry_run=true|false`).

---

## Part 7 - Looking inside the database (read-only is safe)

Open a database session (password is in `.env`):

| | |
|---|---|
| Linux | `PGPASSWORD=<password> psql -h localhost -U tantra factory_tantra` |
| Windows | `psql -h localhost -U tantra -d factory_tantra` |

Useful read-only queries (type them, end with `;`, leave with `\q`):
```
\dt                                                    -- list tables
select username, full_name, is_active from users;
select count(*) from production_logs;
select name, quantity, reserved_quantity from inventory_items;
select kind, qty_delta, note, created_at from inventory_transactions order by id desc limit 10;
select key, value from app_settings;                    -- e.g. auto_assign_enabled
```
Full step-by-step guide (password, inserting, editing, removing, undo): `33_Manual_SQL_Insert_and_Remove_Data`.

**Do not** `UPDATE` or `DELETE` in `inventory_items`, `production_logs`, `inventory_transactions`, `workflow_history` or `xp_awards`; the ledgers are
protected, and the stock totals are kept consistent by the server. Always take a backup before any manual database work.

---

## Part 8 - Quick fixes

| Symptom | First command |
|---|---|
| Phones cannot connect | `./scripts/health.sh` on the server, then open `http://<server-ip>:8000/health` in the phone's browser |
| Server will not start | `tail -n 50 storage/logs/server.log` (or `journalctl -u tantra -n 50`) |
| "database connection" errors | `sudo systemctl status postgresql` (Linux) / Services -> postgresql (Windows) |
| Wrong/forgotten password | Part 5 |
| Disk full / old backups | `ls -lh storage/backups` and delete the oldest after copying them elsewhere |
| After an update, errors about missing columns | `alembic upgrade head` |
| Need to undo a bad change | restore the latest backup (Part 3) |

See `07_Troubleshooting_Guide` for the complete list.

---

## One-page cheat sheet

| Task | Linux | Windows (PowerShell) |
|---|---|---|
| Start | `./scripts/start.sh` | `.\scripts\start.ps1` |
| Stop | `./scripts/stop.sh` | `.\scripts\stop.ps1` |
| Restart | `./scripts/restart.sh` | `.\scripts\restart.ps1` |
| Health check | `./scripts/health.sh` | `.\scripts\health.ps1` |
| Last 50 log lines | `tail -n 50 storage/logs/server.log` | `Get-Content storage\logs\server.err.log -Tail 50` |
| Backup | `python -m scripts.backup` | `.\scripts\backup.ps1` |
| Restore (server stopped) | `python -m scripts.restore FILE.zip --yes` | `.\scripts\restore.ps1 FILE.zip` |
| Apply database updates | `alembic upgrade head` | `.\.venv\Scripts\alembic upgrade head` |
| List accounts | `python -m scripts.reset_account --list` | `.\.venv\Scripts\python -m scripts.reset_account --list` |
| Reset a password | `python -m scripts.reset_account --username owner --set-password` | same, with `.\.venv\Scripts\python` |
| Rename an account | `python -m scripts.reset_account --username owner --new-username NEW --full-name "Full Name"` | same, with `.\.venv\Scripts\python` |
| Load demo data | `python -m seed.sample_data` | `.\.venv\Scripts\python -m seed.sample_data` |

| Address | URL |
|---|---|
| Health | `http://<server-ip>:8000/health` |
| Interactive API page | `http://<server-ip>:8000/docs` |


## Weekly clean-up (V2.2)
The server cleans itself once a week (first check 2 minutes after start, then hourly; it runs when a week has passed). On demand:
```
python -m scripts.cleanup --dry-run      # only count what would be removed
python -m scripts.cleanup                # do it (then VACUUM ANALYZE)
```
Owner in the app / API: `GET /system/retention` (last run, sizes), `POST /system/retention/run?dry_run=true`. Rules and days are `RETENTION_*` in `.env` (see `32_Cleanup_Messages_and_Removals`).
