# Backup and Restore

## What a backup is
One zip per backup in `storage/backups/` named `tantra_YYYYMMDD_HHMMSS.zip`: `db.dump` (full PostgreSQL dump, custom format), `attachments/` (drawings and uploads), `MANIFEST.txt`. Requires `pg_dump` on PATH (Windows: add `C:\Program Files\PostgreSQL\16\bin`).

## Making backups
```
python -m scripts.backup                      # keeps the newest 14
python -m scripts.backup --keep 30
python -m scripts.backup --out D:\Backups
.\scripts\backup.ps1                          # Windows wrapper
```
- **Automatic:** a nightly 02:00 job (installed by the service installer; see [Windows Service Management](../04_Technical/Windows_Service_Management.md)).
- **From the app:** Developer > Maintenance > *Trigger backup* (reason + typed `BACKUP`; audited; the new backup is verified immediately).
- **Every backup is verified** when made: zip integrity, `db.dump` + `MANIFEST.txt` present, `pg_restore --list` readable. A failed verification stops pruning and exits with an error; older backups are kept.
- **Second location:** set `BACKUP_SECONDARY_DIR` (another drive or share). Each verified backup is copied there and the copy is verified. A backup that exists only next to the database is flagged. **Copy backups off the factory computer** (USB drive or another PC): one disk failure or theft would otherwise take both.
- Never delete the last valid backup: clean-up keeps an older valid one when none of the newest verifies.

## Checking
Developer > Maintenance > *Backup history* (verified or problem, size, location), Developer > Overview diagnostics (*No valid backup exists*, *Last valid backup is N h old*), Storage Management. `POST /dev/maintenance/verify-backup` deep-checks one named backup (restore readiness). `POST /storage/backups/restore-test` restores into a throw-away database and checks it; the live database is untouched.

## Restore (command line only, by design)
There is **no restore button in the app or the API**: an unsafe remote restore could destroy production data.
1. Tell people to stop working; **stop the server** (`stop_server.ps1`).
2. Verify the backup (Developer > Maintenance, or `restore-test`).
3. ```
   python -m scripts.restore storage\backups\tantra_20261110_020000.zip --yes
   .\scripts\restore.ps1 storage\backups\tantra_20261110_020000.zip      # Windows wrapper
   ```
   It refuses without `--yes`; first saves the current state as `tantra_prerestore_*.zip`; restores inside one transaction (on failure the database is unchanged); replaces `attachments/`.
4. Start the server; check `/status` and Developer > Overview. After restoring an older backup onto newer code run `alembic upgrade head`.
5. Phones keep working; entries queued offline are re-checked against the restored data (some may be rejected as conflicts).

## Restoring onto a new computer
Install the server, copy the backup zip into `storage/backups/`, run the restore, start. Reuse the old `.env` `SECRET_KEY` to keep phones signed in (a new key just means everyone signs in again). Give the new PC the old fixed IP or update the app's server address.

## Good practice
Test a restore twice a year; keep one backup older than 30 days; back up before every update or migration. Status of verification in V4.0: backup, verify and restore-test were exercised by the automated tests (see [Test Report](../08_Reports/V4_0_Test_Report.md)).
