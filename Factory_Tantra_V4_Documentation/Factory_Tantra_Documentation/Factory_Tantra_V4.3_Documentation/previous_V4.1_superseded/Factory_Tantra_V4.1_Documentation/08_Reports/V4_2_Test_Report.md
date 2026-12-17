# V4.1 Updated: Test Report

| Check | Result |
|---|---|
| Backend suite (all 40 test files + 3 new) | **547 passed, 2 skipped** |
| New tests | `test_v42_order_drawing_manifest.py` (9), `test_v42_task_department_access.py` (4), `test_v42_stock_valuation.py` (3) |
| Updated tests | three drawing tests (auto-link expectation), export column list, migration head (now 0023) |
| Desktop unit tests | 15 passed; type-check and production build clean |
| Upgrade rehearsal | populated database taken to 0020 and upgraded to 0023: no existing rows changed, new tables and columns present |
| Real browser (Chromium, scratch database, real server) | drawings panel + folder picker (9 checks), task departments dialog (5), Stock Value incl. Admin refused (6): all passed |
| Android | **not compiled or run**; three changed Dart files pass a syntax parse only. Run `flutter analyze`, `flutter test`, then try My XP and Notifications > Select on a phone |
| Windows installer / service / firewall | **not run** (no Windows here); scripts reviewed only |

One finding fixed during browser testing: the "Price saved" confirmation disappeared with the dialog; it now shows on the page.
