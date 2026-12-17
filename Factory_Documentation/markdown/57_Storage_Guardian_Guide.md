# Storage Guardian

Background and on-demand storage care. API `/storage/...` (permission `storage.manage`, admin + owner; DB maintenance and restore
test are owner-only). Also shown on the console's *Storage health* page.

* **Dashboard:** database size, index size, drawing storage, attachments, photographs, logs, temporary files, backups, total;
  largest files; duplicate PDFs/attachments (report only); growth per day (from snapshots every 6 h and at each clean-up);
  disk free and **estimated days until full** (only when growth is known - otherwise it says so); last and next clean-up; warnings
  against thresholds you set.
* **Clean-up** (`POST /storage/cleanup`): **preview by default**; `dry_run=false` to delete. Every run is stored with a report.
* **Backups:** each backup is **verified** (zip integrity, contains the database dump, `pg_restore` can read it). Mirror to a second
  location (`BACKUP_SECONDARY_DIR`). **Restore test:** restores into a throw-away database, checks tables / users / migration
  version, drops it. The live database is never touched. Warnings: no backup, no separate location, same drive, none valid.
* **PostgreSQL health** (`/storage/db-health`): table / index sizes, dead rows, autovacuum state, unused indexes (review only),
  connections, whether `pg_stat_statements` is enabled. **Maintenance** (`/storage/db-maintain`, owner): `VACUUM (ANALYZE)` on every table with
  before/after dead-row counts. No index is ever dropped or created automatically.
* **Archiving:** completed orders older than N days can be archived (a reversible flag): hidden from the default list, still searchable
  (`?archived=all`), nothing moves or is deleted and all calculations still include them.

Not implemented: automatic deletion of anything protected (by design), automatic index tuning, connection pooler (not needed at this size).
