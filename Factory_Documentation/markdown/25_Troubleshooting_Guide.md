# Troubleshooting Guide

Always start with: **is the server healthy?** Open `http://<server>:8000/health` in a browser. `{"status":"ok"}` = yes.

## Server not starting
**First step: run `python run_server.py --check` (Windows: `py -3 run_server.py --check`).** It checks Python, packages, `.env`, PostgreSQL, migrations, the owner account and the port, and says what to fix. Then `python run_server.py` repairs most problems by itself.

| Symptom | Cause | Exact fix |
|---|---|---|
| `Address already in use` | Another program (or an old server) uses port 8000 | Linux `sudo lsof -i :8000` / Windows `netstat -ano \| findstr :8000`; stop it, or start on another port `uvicorn app.main:app --port 8001` (and use that port in the app) |
| `ModuleNotFoundError` | Virtual environment not active / dependencies missing | `. .venv/bin/activate` (Windows `.venv\Scripts\activate`) then `pip install -r requirements.txt` |
| `pydantic ... SECRET_KEY` / settings errors | `.env` missing or malformed | Copy `.env.example` to `.env` and fill it in; no spaces around `=` |
| Starts then exits at once | Read `storage/logs/server.log` (scripts) or `journalctl -u tantra -n 50` (systemd) | Fix the error shown (usually database) |

## Database connection failure
| Symptom | Fix |
|---|---|
| `connection refused` on port 5432 | PostgreSQL is not running: Linux `sudo systemctl start postgresql`; Windows *Services -> postgresql-x64-NN -> Start* |
| `password authentication failed for user "tantra"` | The password in `.env` (`DATABASE_URL`) differs from the database user's. Reset: `sudo -u postgres psql -c "ALTER USER tantra WITH PASSWORD 'new'"` and update `.env` |
| `database "factory_tantra" does not exist` | `sudo -u postgres psql -c "CREATE DATABASE factory_tantra OWNER tantra;"` then `alembic upgrade head` |
| `relation "users" does not exist` | Migrations not applied: `alembic upgrade head` |
| `permission denied for schema public` (PostgreSQL 15+) | `sudo -u postgres psql -d factory_tantra -c "GRANT ALL ON SCHEMA public TO tantra;"` |

## Mobile app cannot connect
1. Phone on the **same Wi-Fi** as the server (not mobile data, not guest Wi-Fi with client isolation)?
2. Open `http://<server-ip>:8000/health` in the **phone's browser**. If that fails the problem is network, not the app.
3. Server firewall: Linux `sudo ufw allow from 192.168.1.0/24 to any port 8000`; Windows rule in `02_Server_Setup_Guide` (Private profile).
4. Server IP changed? Reserve a fixed IP (router DHCP reservation) and update the app: menu -> **Server address**.
5. App shows "Cleartext HTTP traffic not permitted" -> the manifest patch is missing: re-run `tool/bootstrap` or add
   `android:usesCleartextTraffic="true"` to `<application>` in `android/app/src/main/AndroidManifest.xml`, rebuild.
6. Using `https://` with a self-signed certificate -> install the certificate on the phone, or use plain http over the VPN.
7. Away from the factory -> connect the VPN first (`03_Remote_Access_Guide`).

## "Invalid username or password" / account locked
- Same message is shown for wrong user and wrong password on purpose.
- After 5 wrong passwords the account is locked for 15 minutes (HTTP 423). Wait, or the owner can set a new temporary password.
- A deactivated employee gets the same message. The owner can reactivate (Team tab).
- Owner (or anyone) forgot the password, or an account must be renamed: on the server run `python -m scripts.reset_account --list` and then `python -m scripts.reset_account --username owner --set-password` (add `--new-username` / `--full-name` to rename). It unlocks the account, ends its sessions and forces a change at next sign-in. Full steps: `15_Server_Operations_Guide`, Part 5.

## WebSocket keeps disconnecting
- The app reconnects automatically (1 s, 2 s, 4 s ... up to 30 s) and refreshes when it is back; lost events are not needed because screens reload and
  missed notifications are pulled.
- Frequent drops on Wi-Fi: check signal; phones sleeping the app in the background (Android battery optimisation) disconnect it - this is normal; data is
  fetched when the app is opened.
- Behind a reverse proxy: it must forward WebSocket upgrades (Caddy does automatically; nginx needs `proxy_set_header Upgrade $http_upgrade; proxy_set_header Connection "upgrade";`).
- Token expired: the app refreshes; if the account was deactivated the socket closes with code 4401 and you are sent to login.

## Synchronisation problems
| Symptom | Meaning / fix |
|---|---|
| Red banner "Offline - N waiting" | Phone cannot reach the server. Work is safe on the phone. It syncs automatically when the server is reachable; or menu -> **Sync status** -> **SYNC NOW** |
| "N update(s) need your attention" | The server rejected something (e.g. the task was reassigned or would overproduce). Open **Sync status**, read the reason, dismiss, and re-enter if still needed |
| Numbers on a task jump after sync | Another person also updated it; the server total is authoritative |
| Queue never empties and no conflicts | Session expired - sign in again; queued work is kept and sent after login |
| Inventory change fails offline | By design: stock changes require the live server |

## Flutter dependency / build errors
| Error | Fix |
|---|---|
| `Could not resolve all dependencies` / version solving failed | Run `flutter pub upgrade` (this project pins ranges that existed when written); then `flutter pub get` |
| Compile errors mentioning a renamed Flutter API | This project was written without a compiler. Fix the line reported by `flutter analyze` (usually a one-word rename) |
| `Execution failed for task ':app:...'` Gradle/Kotlin | `flutter clean`, delete `android/` and run `tool/bootstrap` again so the template matches your Flutter; ensure JDK 17+ (Android Studio's bundled one is fine) |
| `minSdkVersion` too low (secure storage) | In `android/app/build.gradle(.kts)` set `minSdk = 23` |
| `flutter_secure_storage` build error | `flutter pub upgrade flutter_secure_storage` |

## APK installation problems
- "App not installed": an older build signed with a different key is installed - uninstall it first (data on the server is safe; unsynced queue on that phone would be lost, so sync first).
- "Install blocked": allow *Install unknown apps* for the app you opened the APK from.
- "Parse error": the file did not copy completely; copy again.

## Backup restoration failure
- `pg_restore failed ... database left unchanged`: the restore runs in one transaction, so nothing was changed. Read the message. Common: backup made by a **newer**
  PostgreSQL than the installed one (install the same or newer version); `pg_restore` not on PATH.
- "database is being accessed by other users": stop the server first (`scripts/stop.sh`).
- A safety copy of the previous data is saved as `storage/backups/tantra_prerestore_*.zip` before every restore.

## Excel/CSV import rejected
The response lists **every** bad row (`Row 7: unknown material 'SS 304'`). Fix them and upload again - nothing is imported unless the whole file is valid.
Use **Import** -> the app first does a dry run and shows the result. Template: `GET /import/template`.

## Still stuck
Collect: the exact message, `storage/logs/server.log` last 50 lines, `alembic current`, and the output of `/health`.


## V2.2 notes
* **Red box "setState() callback argument returned a Future"** (Mark all read, pull to refresh): fixed in the V2.2 app; update the app.
* **"BOTTOM OVERFLOWED BY n PIXELS" / clipped text on Home or profile**: fixed in V2.2 (content-sized grids, `isExpanded` dropdowns). If you still see one, note the screen and the phone's font-size setting.
* **Auto-assign says "nobody eligible"**: give the employee the stage as a default task (Team -> employee -> TASK PREFERENCES) or link their job title to it; check they are not On leave and the automatic switch / maximum is not blocking them.
* **Cannot remove an order**: it is running and has production - cancel it first. **Cannot remove stock**: it is reserved - release the reservation first.
* **Database or storage growing**: Settings -> System Health shows sizes; `GET /system/retention` shows when the weekly clean-up last ran. Run it now with `python -m scripts.cleanup`.


## V2.3 problems
| Symptom | Cause / fix |
|---|---|
| "A correction for this entry is already waiting" | One open correction per entry. Ask a manager to approve or decline it first. |
| Correction refused (409) "below zero" / "exceed the target" / "arrived from the previous step" | Later work depends on those pieces or the target would be passed. Fix the later entries first, or correct by a smaller amount. |
| Assignment refused (409) "restricted work" | The process is restricted and the person is below the minimum rating. Send an `override_reason`, assess the person, or lower the requirement. |
| "Self-claim refused (403) needs skill level N" | Same rule for self-claiming. Ask a manager for an assessment or training. |
| XP did not change after a correction | External cause class (machine / material / drawing), or a shared-task entry (adjust by hand), or the difference was zero. See the XP movement list in My XP. |
| XP stays Pending | "New XP waits for quality verification" is on: someone with `production.verify` must call `POST /xp/verify/{log_id}`. |
| `PUT /xp/config` 422 "weights must add up to 100" | Fix the weights; nothing was saved. Only the owner can change XP settings. |
| Productivity shows n/a | Not enough timing information (first update on a task, or gap under a minute). It is not counted against anyone. |
| Recommendation list empty | Ratings need 5+ updates or an assessment before suggestions appear. |
| Migration 0009 / 0010 fails | Restore the backup, check the PostgreSQL user can create tables and triggers, run `alembic upgrade head` again and send the message. |

## V3.0 problems
| Symptom | Cause / fix |
|---|---|
| Worker sees "Drawing file is missing / not found on the server" | the PDF was moved / renamed / deleted. Restore it or re-link; run `POST /drawings/scan` |
| "No drawing is linked" | admin links one (guide 53) |
| "changed - not approved" | file changed on disk; link the new version (guide 55) |
| Scan reports an error and nothing is marked missing | the folder / drive is offline - that is the safety rule |
| Console login: "requires https" | `WEB_REQUIRE_HTTPS=true`; use the https address or set it false on a LAN |
| Console login: "owner and administrators" | the role lacks `dashboard.owner` |
| Console sign-in works but pages are empty | no production history yet: departments need 3 days of recorded output before predictions appear |
| Cookie not kept over http on a phone | expected for `Secure`; use https |
| Clean-up says "Database-row clean-up skipped: no verified backup" | make a backup (it verifies itself) |
| Backup script: "FAILED verification" | the zip is damaged; older backups were kept; check disk space and `pg_dump` |
| Installer: `password authentication failed for user "tantra"` during migrations | An earlier attempt left the `tantra` role (and a `.env`) with a different password. Use installer 3.0.1 (it resets the role password to the one in `.env`), or run once: `psql -U postgres -h localhost -c "ALTER USER tantra WITH PASSWORD '<the password inside DATABASE_URL in .env>'"`, then `python -m alembic upgrade head` and `python -m scripts.create_owner --username <u> --full-name <n>` |
| Rehearsal reports a changed row count | read the table named; do not upgrade until understood |
