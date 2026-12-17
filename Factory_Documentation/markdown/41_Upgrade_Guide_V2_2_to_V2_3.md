# Upgrade Guide: V2.2 -> V2.3 (existing installation)

**Before anything: back up.** Windows: `scripts\backup.ps1`; Linux: `python -m scripts.backup`. Keep the backup file somewhere other than the server (guide 17).

## Steps
1. Stop the server (`scripts\stop.ps1` / `./scripts/stop.sh`).
2. Replace the server folder contents with `Factory_Server.zip` (keep your `.env` and the `storage/` folder).
3. Start with `start_server.bat` / `./start_server.sh`. It installs missing packages and runs `alembic upgrade head`, i.e. migrations **0009** and **0010**.
4. Sign in as owner. Check More -> System health: version **2.3.0**, migration head **0010**.
5. Install the new app build (guide 03). Old apps keep working with the V2.3 server (no existing endpoint changed); they just lack the new screens.
6. Optional: More -> XP settings -> switch to Adaptive when you are ready. Until then XP works exactly as in V2.2.

## What the migrations do
* **0009**: creates `xp_transactions` (permanent-row trigger), `production_corrections`, `anomaly_records`. **Opening balance:** every employee's current XP is copied in as one `Opening balance carried over from V2.2` row (owner and zero-XP users get none), so ledger and the XP shown in the app are equal from the first minute. Production history and employees are not touched.
* **0010**: creates `process_skill_requirements`, `skill_profiles`, `skill_assessments` (permanent-row trigger), `training_records`, `task_contributions`, `assignment_overrides`. Nothing is gated until you set a requirement.
* At first start the admin role receives `production.correct`, `production.verify`, `xp.adjust`, `skills.assess` (one-time); only the owner has `xp.configure`. Eight new badges are added.

## Rolling back
`alembic downgrade 0008` drops the new tables **including XP ledger and skill history created since the upgrade**, then restore the V2.2 server code. Employee XP in `employees.xp` stays as it was at the last ledger change. Safer: restore the pre-upgrade backup (guide 17). Tested: upgrade, downgrade and upgrade again on a database holding existing data (opening balance created, data intact).

## After the upgrade - check list
- `GET /xp/me` for an employee: Earned = the XP they had before.
- A test correction on a demo entry, then see the XP movement in My XP.
- Windows scripts were not run in the build environment (as in V2.2); the steps are the same as V2.2.
