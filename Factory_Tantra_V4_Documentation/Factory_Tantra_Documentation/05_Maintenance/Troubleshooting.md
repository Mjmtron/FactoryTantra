# Troubleshooting

Start with **is the server healthy?** `http://<server>:8000/status` (or `/health`).

## Server not starting
Run `py -3 run_server.py --check` (Linux: `python3 run_server.py --check`): it checks Python, packages, `.env`, PostgreSQL, migrations, owner account and port, and says what to fix. Then `py -3 run_server.py` repairs most problems itself.
| Symptom | Cause | Fix |
|---|---|---|
| `Address already in use` | another program/old server on 8000 | `netstat -ano | findstr :8000`; stop it, or use another port |
| `ModuleNotFoundError` | packages missing | `pip install -r requirements.txt` (or run `run_server.py`) |
| settings / `SECRET_KEY` errors | `.env` missing or malformed | copy `.env.example`; no spaces around `=` |
| starts then exits | read `storage\logs\server.log` | fix the error shown (usually the database) |

## Database
| Symptom | Fix |
|---|---|
| `connection refused` on 5432 | start the PostgreSQL service (Services > postgresql-x64-NN) |
| `password authentication failed for user "tantra"` | password in `.env` differs from the database user's: `ALTER USER tantra WITH PASSWORD '...'` and update `.env` |
| `database ... does not exist` | `CREATE DATABASE factory_tantra OWNER tantra;` then `alembic upgrade head` |
| `relation "users" does not exist` | `alembic upgrade head` |
| `permission denied for schema public` (PG 15+) | `GRANT ALL ON SCHEMA public TO tantra;` |

## Phone or browser cannot connect
1. Is Tailscale connected on that device (and on the server)? 2. Open `http://<server>:8000/status` in the device's browser: if that fails the problem is the network, not the app. 3. Is the factory computer on, awake and online? (Remote access cannot work while it is off.) 4. Firewall rule for port 8000 on the Private profile / Tailscale range. 5. Server address changed? Use the Tailscale name, which does not change; update the app (menu > Server address). 6. `Cleartext HTTP not permitted` on Android: the manifest allows cleartext only if the patch is present; prefer Tailscale Serve (https).

## Sign-in
Unknown user, wrong password and deactivated account show the same message on purpose. 5 wrong passwords lock the account for 15 minutes (423). Check Employees > Deactivated/Archived and reactivate. Forgot the owner password: on the server `python -m scripts.reset_account --list` then `python -m scripts.reset_account --username owner --set-password` (unlocks, ends sessions, forces a change).

## Desktop app
| Symptom | Fix |
|---|---|
| Blank page or `/desktop/` 404 | the desktop build is not installed: copy `dist` into `Factory_Server\app\web\desktop` and restart (Developer > Versions shows "not installed") |
| Sent back to sign-in repeatedly | session expired (12 h) or the cookie is blocked; sign in again; over http the cookie is not `Secure` |
| Red error with a request ID | give the ID to the developer (Error Centre) |
| PDF preview blank | the file is missing on the server (see Drawing Vault states) |

## Drawings
`no_drawing_found`: PDF not in the library or its name lacks the drawing number. `choose`: review candidates. `missing_on_server`: moved or drive offline. *Folder browsing is disabled*: set `DRAWING_ALLOWED_ROOTS` and restart. A scan error on a folder usually means the drive is offline or the service account cannot read it.

## Excel import
Every bad row is listed (`Row 7: unknown material`); **any error blocks the whole import**: fix the sheet and preview again. File over 10 MB is refused.

## Sync (Android)
Red banner "Offline - N waiting": work is safe on the phone and syncs by itself; Sync status > SYNC NOW. "N updates need your attention": the server rejected something (reassigned, would overproduce): read the reason, dismiss, re-enter if still needed. Inventory changes fail offline by design.

## Backup restore failure
`pg_restore failed ... database left unchanged`: nothing changed; typical cause is a backup from a newer PostgreSQL than installed, or `pg_restore` not on PATH. Stop the server first. A safety copy `tantra_prerestore_*.zip` exists before every restore.

## Still stuck
Collect: the exact message and request ID, last 50 lines of `storage\logs\server.log` (Developer > Maintenance > service log), `alembic current`, `/status` output; then see [Recovery Procedures](Recovery_Procedures.md).
