# Update and Upgrade

There is **no online update service**. Updates come as a release package (the Server ZIP, and the Android APK if the app changed). Developer > Versions shows what is installed and records when and from which version the last upgrade happened.

## Upgrading V3.1 -> V4.0 (server)
1. **Back up:** `python -m scripts.backup` and copy the zip off the machine. Optionally rehearse: `python -m scripts.upgrade_rehearsal`.
2. Stop the service (`stop_server.ps1`).
3. Extract the V4.0 Server ZIP into a **new** folder next to the old one. Copy over from the old folder: `.env`, `storage\`. Do not copy `app\`.
4. Add to `.env` (optional): `DRAWING_ALLOWED_ROOTS=...`, `ALLOW_SERVICE_RESTART=true` (only if running as the installed service).
5. `pip install -r requirements.txt` (V4.0 adds `psutil` and `httpx`), or just run `run_server.py`, which installs what is missing and applies migrations (backing up first).
6. `alembic upgrade head` -> schema **0017** (adds `error_events`, `drawing_aliases`, `users.deactivated_at/archived_at`; no data is removed or rewritten).
7. Re-run `install_service.ps1` from the new folder so the service points at it (or update the existing task's path).
8. Start; open `/status` (version 4.0.0) and Developer > Versions (schema up to date, desktop frontend present, previous version 3.1.1 recorded).
9. Create the developer accounts (Employees > New account, role developer, strong password).
What survives: all orders, production history, inventory transactions, XP history, audit records, order/component relationships, drawing identities and revisions, employees and sessions. Verified by an automated round trip of migration 0017 and by a rehearsal on a database with data (see [Test Report](../08_Reports/V4_0_Test_Report.md)).

## Desktop frontend only
Rebuild (`npm run build`) and copy `dist` into `app\web\desktop`; restart. No database change.

## Android app
Install the new APK over the old one (same signing key; otherwise uninstall first, after syncing). The server stays compatible with older app builds because V4.0 only adds API fields and endpoints. Apps report their version, shown in Developer > Versions.

## Rolling back
Stop the server; start the old folder; if the schema was upgraded, restore the pre-upgrade backup (`scripts.restore`) **or** `alembic downgrade 0016` (removes only the V4.0 additions, with the old folder's code). Keep the pre-upgrade backup until you are satisfied.

## Release package contents and checks
See [Release Checklist](../06_Development/Release_Checklist.md).
