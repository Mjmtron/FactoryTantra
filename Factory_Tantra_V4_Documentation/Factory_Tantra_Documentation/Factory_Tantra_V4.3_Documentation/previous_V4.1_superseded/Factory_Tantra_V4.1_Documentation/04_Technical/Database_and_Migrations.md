# Database and Migrations

PostgreSQL 14+ (16 tested), accessed with SQLAlchemy 2; schema owned by Alembic (`migrations/versions`, head **0017**). Full table list: [Database Reference](../07_Reference/Database_Reference.md) (64 tables).

## Principles
- Schema changes only through migrations; every upgrade is rehearsed (`python -m scripts.upgrade_rehearsal`) and an existing database is backed up first by `run_server.py`.
- History tables (inventory ledger, production logs, workflow history, XP transactions, skill assessments, inspections, bonus XP) are append-only: triggers reject UPDATE and DELETE. CHECK constraints stop impossible stock.
- Nothing in V4.0 deletes or rewrites business history. Migration 0017 is additive.

## Migration 0017 (V4.0)
Adds `error_events` (Error Centre), `drawing_aliases` (company/product/variant aliases, unique per kind+alias), and `users.deactivated_at` / `users.archived_at` (existing inactive users get `deactivated_at` from their last update). The `developer` role and `dev.*` permissions are created at start-up by `seed_defaults` (data, not schema). Downgrade removes only those objects. Tested: round trip 0017 -> 0016 -> 0017 keeps all users.

## Commands
```
alembic current        # schema version
alembic upgrade head   # apply migrations
alembic downgrade 0016 # only with a backup and a reason
python -m scripts.upgrade_rehearsal
```
Developer > Database shows the same information read-only (tables, row counts, size, migration history, integrity checks).

## Manual data changes
Avoid hand-written SQL on production tables. Prefer the API or scripts (`scripts.reset_account`, `scripts.create_owner`). If you must, take a backup first and never touch the append-only tables.

---

# Appendix: Safe manual SQL (only when the app/API cannot do it)

Take a backup first. Open a session with `psql` (Windows: Command Prompt in `C:\Program Files\PostgreSQLin`; the database password is in `.env` `DATABASE_URL`) or pgAdmin. **The Developer Console deliberately has no SQL console.**

```
BEGIN;                                   -- start: nothing is permanent yet
SELECT ... ;                             -- look at what you are about to change
UPDATE / INSERT / DELETE ... WHERE ... ; -- the change; psql prints "UPDATE 1" = how many rows
SELECT ... ;                             -- look again: is it what you wanted?
COMMIT;                                  -- make it permanent        (or  ROLLBACK;  to throw everything away)
```
If a statement errors, the transaction is "aborted": type `ROLLBACK;` and start again from `BEGIN;`. **The number after UPDATE / DELETE must be what you expect** (1 when you meant one row).

---


**Hide instead of delete** (what the app's Remove buttons do) is preferred. Never insert by hand into ledgers, XP tables or sessions.

`production_logs`, `inventory_transactions`, `workflow_history` and `xp_awards` are **append-only**. Any `UPDATE` / `DELETE` ends with
`ERROR: <table> is append-only (immutable ledger)` and nothing changes. This protects production and stock history from accidents (and from tampering). It also means a row that
history points to cannot be deleted (`violates foreign key constraint`) - hide / archive it instead (Part 6.1). Do **not** disable these triggers.
Correct a mistake by posting a correcting entry in the app (a stock adjustment, a new production update), not by editing history.

---

---
## V4.1 migrations (all additive)
| Revision | Adds | Downgrade |
|---|---|---|
| **0018** `v41_shared_work` | table `task_participants` (unique per task+user; `joined_via`, `shared_by_user_id`, `joined_at`). Backfilled from existing assignees (`backfill_assigned`) and everyone who already logged production on a step (`backfill_logs`). `component_processes.assigned_user_id` is kept (it now means "first / lead", not a lock) | drops the table |
| **0019** `v41_xp_deferred` | table `xp_deferred` (XP earned above the daily cap, released later) | drops the table |
| **0020** `v41_department_description` | `departments.description` (default empty) | drops the column |
Verified on a populated database (2 assigned steps + 1 log-only worker became 3 participants) and by the round-trip tests that run `downgrade base` / `upgrade head` on every test session. Always back up first.
