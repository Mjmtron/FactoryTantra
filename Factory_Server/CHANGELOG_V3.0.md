# Changelog - 3.0.0

**Migrations (additive):** 0011 Drawing Vault; 0012 step requirement + workspaces + extra job titles; 0013 Storage Guardian + order archive flag; 0014 order finance.

**New API groups:** `drawings`, `workspaces`, `storage`, `owner`, `/auth/web/*`. 256 endpoints in total (guide 21).

**New services:** `drawings` (PDF indexing, change detection, links, access rules), `workspaces`, `storage_guardian`, `owner_analytics`; background tasks: timed drawing scan, storage snapshots / weekly clean-up (via the Guardian).

**Desktop console:** `app/web/owner/` served at `/owner-console/` (CSP-hardened, no external assets).

**Scripts:** `scripts/upgrade_rehearsal.py` (new), `scripts/backup.py` (verifies, mirrors to `BACKUP_SECONDARY_DIR`, keeps old backups when verification fails).

**Behaviour changes to know:** audit-log pruning is off by default (`RETENTION_AUDIT_DAYS=0`); the weekly clean-up never prunes the last valid backup and database-row clean-up waits for a verified backup newer than 48 h; the server also writes a rotating `storage/logs/tantra.log`; failed sign-ins are audited; `GET /orders` hides archived orders unless `archived=all|only`.

**New permissions:** `drawings.manage`, `storage.manage` (granted to admin once), `finance.read`, `finance.write` (owner only).

**Tests:** 299 (233 inherited + 66 new). Not covered: see `26_Testing_Report` in the documentation.

## 3.0.1 - installer fix (found on a real Windows PC)
`scripts/install.ps1`: when the PostgreSQL role (`tantra`) already existed and `.env` was kept, the role kept its old password, so migrations failed with
"password authentication failed for user tantra" - and the script still printed "Done". Now: asks for the `postgres` password once (or reads `TANTRA_PG_PASSWORD`),
resets the role's password to the one in `.env` when the role exists, and stops at the first failing step (PostgreSQL command, migrations, owner creation).
Tested on Linux with PowerShell 7 in exactly that situation; not re-run on Windows.
3.0.2: the installer no longer fails when an owner account already exists (it says so and points to `python -m scripts.list_users` and `python -m scripts.reset_password`); new `scripts/list_users.py`.
