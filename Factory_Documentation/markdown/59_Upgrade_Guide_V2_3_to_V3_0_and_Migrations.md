# Upgrade V2.3 -> V3.0 and the migration guide

Migrations (all additive, none edits or deletes existing rows):

| No. | Adds |
|---|---|
| 0011 | `drawing_folders`, `drawing_files`, `component_drawings` |
| 0012 | `component_processes.requirement / skip_reason / skipped_by / skipped_at`, `processes.workspace`, `employee_job_titles`; existing processes get a workspace by name |
| 0013 | `cleanup_runs`, `storage_snapshots`, `orders.archived_at / archived_by` |
| 0014 | `order_financials`, `order_costs` (append-only, voidable) |
| 0015 (V3.1) | `components.bending_required/bending_source`, `suborders.original_suborder_number`, deletable workflow history of a deleted part, FK rules - see guide 61 |

## Safe procedure
1. **Rehearse first** (changes nothing live): `python -m scripts.upgrade_rehearsal`. It makes a backup, verifies it, restores it into a scratch
   database, runs the migrations **on the copy**, compares the row counts of 13 protected tables, drops the copy, and prints
   PASSED / FAILED. Tested: a V2.3-state database with production data upgraded on a copy with identical row counts while the live
   database stayed at 0010.
2. Stop the server, copy the new server files over the old (keep `.env` and `storage/`), start the server (`start_server.bat`). The launcher
   backs up an existing database and applies the migrations.
3. Check **System Health** (version 3.0.0, migrations up to date) and the console's Storage page.
4. **Rollback:** restore the backup (`python -m scripts.restore ...`, guide 17), or `alembic downgrade 0010` (tested: it removes only the V3 tables / columns; V2.3 data is untouched).
5. New permissions (`drawings.manage`, `storage.manage`) are granted to the admin role once; finance permissions stay owner-only.
Mobile app 3.0.0 is built for the V3 server. (Running the old V2.3 app against the V3 server was not tested.)
