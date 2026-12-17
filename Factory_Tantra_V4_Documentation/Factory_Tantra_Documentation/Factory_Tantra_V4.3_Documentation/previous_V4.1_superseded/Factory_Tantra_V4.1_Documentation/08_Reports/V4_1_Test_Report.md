# V4.1 Test Report

## Backend (pytest + PostgreSQL 16, Linux)
* **Last complete full run: 520 passed, 1 skipped, 0 failed** (about 6 minutes). It exercises the real migrations (`downgrade base`, `upgrade head`) every session.
* **After that run, 9 tests were added** and each passed when run alone: `test_v41_notifications_finance` (3), `test_v41_inventory_sheets` (3), `test_v41_machines` (1), cancelled-order XP in `test_v41_shared_work` (2) and the earlier permission/drawing additions were inside the 520. A full run after them was started twice; one was killed when the sandbox stopped PostgreSQL, the other was still running (95%, no failure reported) when packaging began. **Run the whole suite first.**
* Four older tests were updated on purpose (they encoded the assignee lock or the old migration head); one version-number set moved to 4.1.0.

## Desktop
Type-check clean; 15 unit tests pass; production build 4.1.0.

## Browser (Playwright, real server + database)
| Script | Result |
|---|---|
| audit search + QR labels + Quality tabs through the dev proxy | 13/13 |
| shared work with three employees | 10/10 |
| departments (create, members, delete blocked, hand-over) | 8/8 |
| roles and permissions | 9/9 (Admin refused on every finance route, checked separately) |
| drawing workflow (folder name with a space; link; worker and colleague open the PDF) | 10/10 |
| notifications, inventory, sheets, profitability | 18/18 |
| machines | 6/6 |
| quality control (anomalies + corrections) | anomalies/rework steps passed; the correction steps were being re-run after a fix and **did not complete** |

## Migration check on populated data
With a `pg_dump` taken first, 2 assigned tasks and 1 log-only worker became 3 participants (0018); downgrade/upgrade round-trip clean.

## Manual checks to do on your side
1. Windows install or upgrade (Installation Guide, section A8 / B).
2. Drawing Vault: register your folder, **Check**, link an order, open each part.
3. Phone: Available tasks shows "Join" and "N working"; TEAM sheet opens; progress and offline sync still work; install over the old APK.
4. One real order: three people log on different days, finish, look at XP in **Orders > XP** and **My Work**.
