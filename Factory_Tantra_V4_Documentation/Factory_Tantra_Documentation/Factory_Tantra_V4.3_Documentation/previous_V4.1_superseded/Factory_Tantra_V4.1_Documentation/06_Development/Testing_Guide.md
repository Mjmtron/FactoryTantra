# Testing Guide

## Backend (pytest, PostgreSQL)
Needs a PostgreSQL server and two databases (the tests create their own schema through the real migrations, down to `base` and back up to `head`, so the migrations themselves are exercised every run).
```
set TANTRA_TEST_DATABASE_URL=postgresql+psycopg://tantra:PASSWORD@localhost:5432/factory_tantra_test   (see tests/conftest.py)
python -m pytest tests -q --ignore=tests/console_e2e --ignore=tests/test_perf_v3.py
```
Takes 6 to 7 minutes. **V4.1 result: the last COMPLETE run was 520 passed, 1 skipped, 0 failed.** 9 tests were added after it (`test_v41_notifications_finance`, `test_v41_inventory_sheets`, `test_v41_machines`, two cancelled-order XP tests in `test_v41_shared_work`); each passed when run on its own, but one complete run of the whole suite after them was not finished. **Run the full suite first thing.** The skipped test needs a real Windows service.

### V4.1 test files
| File | What it proves |
|---|---|
| `test_v41_audit_labels.py` | partial / case-insensitive audit search, filters, pagination, read-only; QR `duplicate_policy` contract; Quality routes |
| `test_v41_shared_work.py` | department task visible to all; A/B/C continue across days; join/share; no leave/remove; completion recorded once by the right person; XP split to everyone who worked, once; rejected-only worker paid; cap carry-over; cancelled-order settlement |
| `test_v41_departments.py` | create/describe/members/process mapping; delete refused with open work, hand-over; permissions |
| `test_v41_permissions.py` | every route classified; only allow-listed public routes; every role refused (403) where it lacks the permission; owner-only areas; employee least privilege; cross-user data; owner configures admin |
| `test_v41_drawing_chain.py` | browse limited to approved roots; scan; match by drawing number incl. R2/v3 names; link; each part opens its own PDF; shared work access; missing/renamed/moved; diagnostics; re-register |
| `test_v41_notifications_finance.py` | unread, bulk, filters, delete mine only; finance transportation, variance, nothing assumed, owner only |
| `test_v41_inventory_sheets.py` | ledger corrections with reasons, low stock, sheet issue/return/adjust, used/remaining, history, permissions |
| `test_v41_machines.py` | machine lifecycle |
Four older tests were changed on purpose because they encoded the old assignee lock (exclusive claim race, offline-sync conflict after reassignment) or the old migration head.

## Desktop
```
npm ci --legacy-peer-deps      (a peer-dependency conflict between @testing-library/jest-dom 8 and vitest 2 stops plain `npm ci`)
npx tsc --noEmit               type-check (clean)
npx vitest run                 15 unit tests
npm run build                  production bundle -> dist (copy to Factory_Server\app\web\desktop)
```
### Browser tests (Playwright)
The V4.1 browser checks drove the real desktop against a real server and database: audit search, QR labels, Quality tabs, shared work with three employees, departments, roles, drawing workflow with a folder name containing a space, notifications/inventory/sheets/profitability (18 checks), machines. The scripts are in `tests/browser/` of the server package. Run: start the server (with `DRAWING_ALLOWED_ROOTS` pointing at a folder with PDFs), start `npm run dev`, then `python tests/browser/<script>.py`.

## Android
`flutter test` (the project's own unit tests) and `flutter analyze`. **The V4.1 Android changes (Join / "N working", Team sheet, version bump) were not compiled or run**: no Flutter SDK was available. They use only existing helpers and patterns and the files were checked for balanced syntax. Please run `flutter analyze` and the manual checks in the Test Report before releasing the APK.
