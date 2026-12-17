# Environment Variables

> Generated from the V4.0.0 source code by `tools/gen_reference.py`. Do not edit by hand: change the code and regenerate.

Set in the `.env` file next to `run_server.py` (or as real environment variables). Names are the setting names in upper case. Changes need a server restart.

| Variable | Default | Meaning |
|---|---|---|
| `APP_NAME` | 'Factory Tantra Server' |  |
| `DATABASE_URL` | (generated at install; secret) |  |
| `SECRET_KEY` | (generated at install; secret) |  |
| `ACCESS_TOKEN_MINUTES` | 30 |  |
| `REFRESH_TOKEN_DAYS` | 14 |  |
| `STORAGE_DIR` | 'storage' |  |
| `MAX_UPLOAD_MB` | 25 |  |
| `ALLOWED_UPLOAD_EXT` | '.pdf,.png,.jpg,.jpeg,.dxf,.dwg,.xlsx,.csv,.txt' |  |
| `RATE_LIMIT_LOGIN` | '10/minute' |  |
| `RATE_LIMIT_DEFAULT` | '300/minute' |  |
| `CORS_ORIGINS` | '*' |  |
| `RETENTION_ENABLED` | True |  |
| `RETENTION_INTERVAL_DAYS` | 7 |  |
| `RETENTION_NOTIFICATIONS_READ_DAYS` | 7 | read notifications |
| `RETENTION_NOTIFICATIONS_ALL_DAYS` | 30 | any notification, read or not |
| `RETENTION_AUDIT_DAYS` | 0 | audit_logs rows. v3.0: 0 = keep (audit trail is protected); set a number of days to opt in |
| `RETENTION_SESSIONS_DAYS` | 15 | login sessions (refresh tokens live 14 days) / revoked ones after 7 |
| `RETENTION_EXCEL_DAYS` | 30 | previewed / rejected / failed Excel imports (rows + stored file) |
| `RETENTION_EXCEL_APPLIED_DAYS` | 90 | applied imports older than this keep only their summary (not the latest of an order) |
| `RETENTION_ORPHAN_FILE_DAYS` | 7 | uploaded files no database row points at |
| `RETENTION_BACKUPS_KEEP` | 14 | newest backup ZIPs to keep |
| `SG_TMP_HOURS` | 24 | files in storage/tmp |
| `SG_FAILED_UPLOAD_DAYS` | 7 | fragments / failed uploads in storage/uploads_tmp |
| `SG_DEBUG_LOG_DAYS` | 30 | rotated logs in storage/logs |
| `SG_CACHE_MAX_MB` | 500 | preview/thumbnail cache is evicted (oldest first) beyond this size |
| `SG_REQUIRE_BACKUP_HOURS` | 48 | DB-row clean-up needs a verified backup newer than this (0 = not required) |
| `SG_WARN_DISK_PCT` | 85 |  |
| `SG_WARN_DB_GB` | 20 |  |
| `SG_WARN_TOTAL_GB` | 100 |  |
| `BACKUP_SECONDARY_DIR` | (empty) | second location for backups (other drive / network share). Strongly recommended |
| `WEB_SESSION_HOURS` | 12 | browser sessions end after this long, whatever the activity |
| `WEB_REQUIRE_HTTPS` | False | true: browser login is refused over plain http (except localhost). Set true for internet-facing proxies |
| `DRAWING_ALLOWED_ROOTS` | (empty) | v3.1: ';'-separated approved server directories for drawing folders. Empty = any folder an administrator names |
| `DRAWING_CHECK_TIMEOUT_S` | 5 | v3.1: a network share that does not answer within this time is reported "unavailable" instead of hanging |
| `DRAWING_SCAN_MINUTES` | 30 | v3.0 background drawing-vault rescan (stat-only; unchanged files are not re-read). 0 disables. |
| `ALLOW_SERVICE_RESTART` | False | V4.0: true ONLY when the server runs under the Windows service / supervisor that restarts it after exit |
| `SERVICE_NAME` | 'FactoryTantra' | V4.0: name shown in diagnostics (the installed Windows service / scheduled task) |
| `BCRYPT_ROUNDS` | 12 | password hashing cost; tests lower it for speed. Keep >= 12 in production. |
