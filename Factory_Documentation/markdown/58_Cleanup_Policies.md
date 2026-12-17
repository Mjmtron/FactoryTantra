# Clean-up policies

| Data | Default | Setting (env / `PUT /storage/config`) |
|---|---|---|
| Temporary files (`storage/tmp`) | 24 h | `SG_TMP_HOURS` / `tmp_hours` |
| Failed upload fragments (`storage/uploads_tmp`) | 7 days | `SG_FAILED_UPLOAD_DAYS` |
| Preview / thumbnail cache (`storage/cache`) | oldest evicted above 500 MB | `SG_CACHE_MAX_MB` |
| Debug logs (`storage/logs`, rotating) | 30 days | `SG_DEBUG_LOG_DAYS` |
| Sessions, read / old notifications, Excel import data | existing V2.2 rules (guide 32) | `RETENTION_*` |
| **Audit log** | **kept** (V2.2 pruned at 90 days; V3 default is 0 = keep) | `RETENTION_AUDIT_DAYS` |
| Backups | newest 14 (never the last verified one) | `--keep` |

**Never cleaned automatically:** completed orders, production history, XP ledger, inventory transactions, quality / rejection /
rework records, approved drawings and their history, drawing files, finance entries, backups beyond the retention count. There is
no deletion path for these in the Storage Guardian.

**Safety checks before every deletion:** the target must be a regular file inside `tmp`, `uploads_tmp`, `cache` or `logs`; symbolic
links are skipped; a file a database record refers to is skipped; unreadable files are skipped; every skip is a warning; database-row clean-up
runs only when a **verified backup newer than 48 h** exists (`SG_REQUIRE_BACKUP_HOURS`); the run (what, how much, warnings) is stored and audited.
Permanent deletion of protected information would need an explicit, separately approved procedure that V3 does not provide.
