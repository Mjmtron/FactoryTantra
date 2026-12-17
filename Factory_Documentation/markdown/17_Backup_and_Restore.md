# Backup and Recovery Guide

## What is backed up
One zip per backup in `storage/backups/` named `tantra_YYYYMMDD_HHMMSS.zip` containing:
`db.dump` (full PostgreSQL dump, custom format), `attachments/` (drawings and uploads), `MANIFEST.txt`.

## Make a backup
```bash
python -m scripts.backup               # keeps the newest 14 backups
python -m scripts.backup --keep 30
python -m scripts.backup --out /mnt/usb/factory-backups
```
Windows: `.\scripts\backup.ps1`. Requires `pg_dump` on PATH (installed with PostgreSQL; on Windows add
`C:\Program Files\PostgreSQL\16\bin` to PATH).

**Automatic:** the installer with `--service` / `-Service` schedules a nightly 02:00 backup (cron / Task Scheduler). Check
`storage/backups/backup.log` (Linux). **Copy the files off the computer** - a backup on the same disk does not protect against disk failure or theft.
Simple options: a USB drive and a weekly copy, or `rsync`/`robocopy` to another PC.

## Restore
1. **Stop the server** (`scripts/stop.sh`, `.\scripts\stop.ps1`, or `sudo systemctl stop tantra`).
2. ```bash
   python -m scripts.restore storage/backups/tantra_20261110_020000.zip --yes
   ```
   Windows: `.\scripts\restore.ps1 storage\backups\tantra_20261110_020000.zip`.
   - Refuses to run without `--yes` (it replaces **all** current data).
   - First saves the current state as `tantra_prerestore_*.zip`.
   - Restores inside one transaction: if anything fails the database is left unchanged.
   - Replaces the `attachments/` folder with the backup's.
3. Start the server and check `/health`. Phones keep working; anything queued offline on phones will be re-checked against the restored data (it may be rejected as a conflict if it no longer fits).

## Restoring onto a new computer
Install the server (`02_Server_Setup_Guide`), copy the backup zip into `storage/backups/`, run the restore command, start the server, and point the phones
at the new address (or give the new PC the old fixed IP). Reuse the old `.env` `SECRET_KEY` to keep phones signed in; a new key just means everyone signs in again.

## Verified
The backup -> delete data -> restore cycle was executed during development: users and an uploaded file came back, a safety backup was created, and the command
refused to run without `--yes`.

## Good practice
- Test a restore on a spare PC twice a year.
- Keep at least one backup that is older than 30 days (set `--keep` accordingly).
- Before any update or migration: `python -m scripts.backup`.


## V2.1 notes
- Backups are zip files made by `python -m scripts.backup` (database dump + attachments + Excel originals under `storage/`). Restore with
  `python -m scripts.restore <zip> --yes` while the server is stopped; it first writes a `tantra_prerestore_*` safety backup. There is deliberately
  **no restore button in the app** (an unsafe remote restore could destroy production data).
- **Verified for V2.1** on a real database: backup -> destroy all tables -> restore -> identical counts and migration revision (`0007`).
- The owner's **System health** screen shows the newest backup and warns when there is none in the last 36 hours.
- After restoring an older backup onto newer code run `alembic upgrade head`.
- Keep a copy of `storage/backups` **off the factory computer** (USB drive or another PC) - a backup next to the database does not survive a dead disk.


## V2.3
The new tables are inside the same database dump, so the existing backup and restore scripts cover them. Take a backup **before upgrading** (guide 41). Restoring an older (V2.2) backup into a V2.3 server and running `alembic upgrade head` recreates the new tables empty and adds the XP opening balances.

## V3.0 additions
* **Every backup is verified** when it is made (zip integrity, `db.dump` + `MANIFEST.txt`, `pg_restore --list`). A failed verification stops pruning and exits with an error; older backups are kept.
* **Second location:** set `BACKUP_SECONDARY_DIR` (another drive / share). The backup script copies each verified backup there and verifies the copy. A backup that exists only next to the database is flagged by the dashboard.
* **Never the last valid backup:** the weekly clean-up keeps an older valid backup when none of the newest verifies.
* **Restore test:** `POST /storage/backups/restore-test` restores into a throw-away database and checks it (the live database is untouched).
* **Upgrade rehearsal:** `python -m scripts.upgrade_rehearsal` (guide 59).
* Recovery steps are unchanged: `python -m scripts.restore <zip>` after stopping the server.
