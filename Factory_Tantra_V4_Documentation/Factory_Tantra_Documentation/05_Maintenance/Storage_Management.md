# Storage Management

The Storage Guardian runs in the background and on demand (`/storage/...`, permission `storage.manage`; database maintenance and restore test are owner-only; desktop: *Storage Management*).

- **Dashboard:** database size, indexes, drawing storage, attachments, logs, temporary files, backups, total; largest files; duplicate PDFs/attachments (report only); growth per day; disk free and **estimated days until full** (only when growth is known); last/next clean-up; warnings against thresholds (`SG_WARN_DISK_PCT` 85, `SG_WARN_DB_GB` 20, `SG_WARN_TOTAL_GB` 100).
- **Clean-up:** `POST /storage/cleanup` **previews by default**; `dry_run=false` deletes. Every run is stored with a report. Retention (days; 0 disables): read notifications 7, all notifications 30, sessions 15, Excel previews 30, applied Excel summaries 90, orphan files 7, backups kept 14, audit rows 0 (kept). **Production, inventory and XP ledgers are never touched.**
- **Backups:** verified, mirrored to `BACKUP_SECONDARY_DIR`; warnings when none, none valid, same drive, or no second location. See [Backup and Restore](Backup_and_Restore.md).
- **PostgreSQL health:** table/index sizes, dead rows, autovacuum, unused indexes (review only), connections. *Maintenance* (`/storage/db-maintain`, owner) runs `VACUUM (ANALYZE)` with before/after dead rows. No index is ever dropped or created automatically.
- **Archiving:** completed orders older than N days can be archived (reversible flag): hidden from the default list, still searchable, nothing deleted, calculations still include them.
Not implemented: automatic deletion of anything protected (by design), automatic index tuning.
