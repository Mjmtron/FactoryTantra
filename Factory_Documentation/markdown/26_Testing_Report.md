# Testing Report (V2.3 on top of V2.2)

Rule followed: nothing is claimed to pass unless it was executed in this build session (Ubuntu 24, Python 3.12, PostgreSQL 16, Dart SDK 3.14.0). **No Flutter SDK was available** (only the plain Dart SDK), so the Flutter screens were not compiled or run.

## V2.3 - executed and PASSED
| What | Result |
|---|---|
| Server suite `python -m pytest -q` | **233 passed, 0 failed** (187 from V2.2 + 46 new) |
| New: `tests/test_awi_core.py` | 18: engine validation / bounds / rework, ledger mirrors legacy XP and the employee cache, replay (`client_op_id`) awards XP once, ledger append-only at database level, adaptive pending -> verify -> earned (idempotent), config permissions and validation, XP adjust (reason, permission, never below zero, privacy), correction request / approve / decline / duplicate / ownership / validation / limits, external causes never cost XP, anomaly flags (recorded, not blocking, reviewable), bonus XP through the ledger, `my-entries` |
| New: `tests/test_skills.py` | 16: rating bands, production builds ratings but is capped without an assessment, clean vs rejected work, assessments (permission, audit, no self-assessment, privacy), training, restricted-process gating (manual assign needs a recorded reason, soft warning, no requirement = V2.2 behaviour), auto-assign never gives restricted work to the unqualified and prefers the skilled, claim gating, shared-task XP split adds up exactly, shared-entry correction rule, pending shared XP released for every contributor, recommendations |
| New: `tests/test_performance.py` | 11: productivity vs standard time, machine downtime excluded, unmeasurable = None (neutral), adaptive XP stores measured factors, consistency needs history, performance access rules and content, corrections attributed to the original employee, external causes labelled, achievements (awarded once, bonus XP, manual rules), leaderboards (separate, positive-only, privacy), dashboard (facts vs generated suggestions, permission) |
| New: `tests/test_migration_0009.py` | 1: on a database holding existing users and XP: upgrade to 0008, insert data, upgrade to 0009 (opening balance exactly one row, owner / zero-XP users none, data intact), downgrade, upgrade to 0010, downgrade to 0009, upgrade again |
| Fresh-install smoke test | New empty database -> `alembic upgrade head` -> create owner -> real `uvicorn` server -> HTTP: `/health` 200, login, `/xp/config`, `PUT /xp/config` (valid and invalid weights -> 422), `/dashboard/intelligence`, `/leaderboards`, `/anomalies`, `/system/health` reports **2.3.0** |
| Documentation generated from the code | `python -m scripts.gen_docs` (API reference: 198 endpoints, ER and architecture diagrams, `openapi.json`) |
| `dart analyze lib/core tool` (type-check of the pure-Dart core including the new `lib/core/v23/` and the harnesses) | **No issues found** |
| Live Dart harness `tool/verify_v23.dart` (NEW) against a running V2.3 server with fresh demo data | **39 / 39** - runs the app's real `V23Api` and `awi_rules` code: XP settings and permissions, ledger award, correction request / approval / XP difference / history, skills + assessment + training, performance, badges, boards, flags, dashboard, privacy between colleagues |
| Live Dart harness `tool/verify_core.dart` (existing, V2.2) against the V2.3 server (fresh data) | **41 / 41** - no regression |
| Live Dart harness `tool/verify_v21.dart` (existing, V2.2) against the V2.3 server (fresh data) | **47 / 47** (one expectation updated: it hardcoded server version `2.1.0`; it now accepts any `2.x`) |
| `dart format -o none lib test tool` (official parser) and an independent tree-sitter parse of every file | **no syntax errors** (82 files formatted by `dart format`; the tree-sitter parse covered the 79 files that existed before the harness and tests were added); all relative imports resolve |
| Hand check of every widget / API signature the new screens use against the existing code | Done (AsyncView, StatTile, SectionCard, GameBar, Field, runGuarded, ApiClient verbs, JSON helpers) |

## V2.3 - NOT executed (be aware)
| What | Why / status |
|---|---|
| `flutter analyze`, `flutter test`, `flutter build apk`, running the app | No Flutter SDK / pub.dev. **The 8 new screens (`lib/features/awi/`), the More-menu change and `test/v23_core_test.dart` are syntax-checked only, NOT type-checked or run.** The code they call (`V23Api`, `awi_rules`) IS type-checked and was exercised live (above). Expect small fixes in the screens (a wrong name, deprecation infos). |
| Windows scripts, Docker, real phones, QR scanning, factory Wi-Fi / VPN, iOS build | Not tested (same as V2.2). |
| Flutter widget tests of the new screens | Not written. |

## The 15 scenarios from the specification
| # | Scenario | Status |
|---|---|---|
| 1 | Wrong quantity entered | Tested (correction approve / XP difference / history kept) |
| 2 | Same update submitted twice | Tested (`client_op_id` replay gives one log and one XP award; hand-typed duplicate is flagged) |
| 3 | Internet lost during submission | **Partly**: the server-side retry safety is tested; the app's offline queue was not re-run (no Flutter) |
| 4 | Machine stops during production | Tested (downtime excluded from productivity) |
| 5 | Material found defective | Tested (external cause: no XP loss, counted as external) |
| 6 | Two employees share a task | Tested (split adds up exactly; pending XP released for both) |
| 7 | Beginner receives a complicated task | Tested (restricted requirement refuses, override needs a recorded reason, auto-assign skips) |
| 8 | Experienced employee trains a beginner | **Partly**: training with a trainer and the training bump are tested; the Training Mentor badge path is not directly tested |
| 9 | Rejected part is reworked | **Partly**: engine rework factor is tested; no end-to-end rework-then-complete test |
| 10 | Employee corrects an earlier entry | Tested |
| 11 | Admin approves an XP adjustment | Tested as permission + reason + audit + floor at zero. There is no two-person approval workflow for adjustments |
| 12 | Production completed after the deadline | Existing V2.2 tests cover the legacy time bonus. The adaptive engine does not use lateness (not tested because not implemented) |
| 13 | Employee changes departments | **Not tested** (ratings are per employee and process, so they follow the person) |
| 14 | Server restarts during synchronisation | **Partly**: replay safety is tested at API level; a real restart mid-sync was not performed |
| 15 | Migration on an existing installation | Tested |
No scenario was observed to corrupt production data or XP history in the tests that ran; scenarios marked partly / not tested are open.

# Earlier reports (V2.2)

Rule followed: nothing is claimed to pass unless it was executed. Numbers come from real runs (Ubuntu 24, Python 3.12, PostgreSQL 16, Dart 3.14).

## V2.2 - executed and PASSED
| What | Result |
|---|---|
| Server suite `python -m pytest -q` | **187 passed, 0 failed** (163 earlier + 24 new in `tests/test_v22.py`) |
| New tests cover | default-task eligibility (never-logged-in employee, Unavailable, On leave), switch-on / preference-change pick-up, mark-all-read / delete / clear, edit / unsend (permissions), owner without XP, admin XP for assign + stock + daily cap, "Working" auto-clear, order erase / archive / restore / number reuse, department / machine / stock removal rules, weekly clean-up (what is removed, what is kept, dry run, Excel imports, sessions, orphan files, backups, owner-only API) |
| Migration 0008 applied to a database already holding demo data (0007 -> 0008), then downgrade to 0007 and upgrade again | Passed |
| Live Dart harness `tool/verify_core.dart` against the upgraded server | **41 / 41** |
| Live Dart harness `tool/verify_v21.dart` against the upgraded server | **47 / 47** |
| `dart analyze lib/core tool/verify_core.dart tool/verify_v21.dart` (pure-Dart core incl. the changed `NotificationItem`) | No issues found |
| Parser check (`dart format`) of every file under `lib/` | No syntax errors |

## V2.2 - NOT executed (be aware)
The build environment has no Flutter SDK and cannot reach pub.dev, so **`flutter analyze`, `flutter test` and running the app on a phone were not possible**. The Flutter screens changed in V2.2 are
parser-checked only (brackets / syntax), not type-checked. Please run `flutter analyze` and `flutter test`, then try on a phone:
`lib/ui/widgets.dart` (AsyncView refresh fix, StatTile, StatGrid), `features/alerts/notifications_screen.dart` (new Sent messages screen), `features/team/team_screen.dart` (departments dialog, machine remove),
`features/team/worker_profile_screen.dart`, `features/owner/owner_dashboard_screen.dart`, `features/worker/worker_home_screen.dart`, `task_card.dart`, `availability_card.dart`,
`features/orders/order_detail_screen.dart` + `orders_screen.dart` (remove / restore), `features/inventory/inventory_screen.dart` + `sheet_inventory_screen.dart` (remove), `staff_dialogs.dart` (dropdowns).
The Mark-all-read cause was diagnosed from your screenshot (a Flutter `setState` returning a Future) and fixed in code; the fix itself needs your phone to confirm.

## Server unit / integration suite by file (V2.2: 187 in total; V2.1 detail follows)
`test_v22` 24 (new). Earlier files unchanged except `test_v21` (default tasks now make an employee eligible) and `test_phase4` (version / migration head).

---

# Earlier report (V2.1)

Rule followed: nothing is claimed to pass unless it was executed. Numbers below come from real runs in the build environment
(Ubuntu 24, Python 3.12, PostgreSQL 16, Dart 3.14).

## Executed and PASSED
| What | Result |
|---|---|
| Server test suite `python -m pytest -q` (also re-run from a freshly extracted `Factory_Server.zip`) | **163 passed, 0 failed** |
| Dart core live harness `tool/verify_core.dart` (original) against the V2.1 server | **41 / 41** |
| Dart core live harness `tool/verify_v21.dart` (new) against the V2.1 server | **47 / 47** |
| `dart analyze lib/core` | No issues found |
| Migrations 0001 -> 0007 from empty; downgrade / upgrade round trips; data-preserving upgrade tests for 0004, 0005, 0006 | Passed (inside the suite) |
| Sample data loader on a fresh V2.1 database | Passed |
| Backup -> destroy all tables -> restore | Passed (same row counts and revision `0007`) |
| **Server start-up without a virtual environment** (fresh extraction of the ZIP, system Python 3.12, `run_server.py`): empty machine with only PostgreSQL -> installs packages, creates `.env`, DB user + database, applies 7 migrations, creates the owner, serves `/health`, owner login works | Passed |
| Same launcher: second start; wrong database password (repaired); port in use (clear message); database missing without administrator access (prints the SQL); PostgreSQL stopped (clear message, no traceback) | Passed |
| Same launcher on an OLD revision-0003 database with a supervisor | Passed: backup made, upgraded to 0007, supervisor -> employee with XP / workstation kept |
| `scripts/start.sh`, `health.sh`, `stop.sh` with no `.venv` | Passed |
| Test-suite run from the extracted ZIP with system Python (`requirements-dev.txt`) | **163 passed** |
| Concurrent task claim, 8 simultaneous employees | Exactly 1 winner, 7 conflicts, 1 audit row |
| Concurrent approval of the same Excel preview, 4 requests | Exactly 1 applied |

### Server tests by file (163 in total)
`test_auth` 13, `test_inventory` 15, `test_production` 17, `test_staff` 20, `test_misc` 25, `test_integration` 1 (full factory scenario),
`test_live_consistency` 2, `test_v21` 17 (roles, supervisor migration, preferences, availability, claiming, concurrency, assignment engine, cancel / reschedule / audit,
departments), `test_sheets` 14 (specifications, thickness ranges, stock, issue / return / adjust, immutability, reports, migration 0005),
`test_excel` 26 (preview without side effects, spec examples, quantity / material rules, missing components, ambiguity, duplicates, mapping, .xls / .csv, customer annexure
layout, stale preview, history, bulk editor, migration 0006), `test_phase4` 13 (templates, tree, dashboard, QR / scan, drawing pages, rework, reports, bottlenecks,
System Health, require-machine rule).
Test areas requested in the specification: authentication, owner / admin / employee permissions, supervisor migration, profile editing, self-assignment, concurrent
claiming, inventory receipt / subtraction, department consumption, stock calculations, Excel imports and updates, quantity and material revisions, missing components,
duplicate detection, migrations, audit history - **all covered by executed tests**.

## NOT executed (be aware)
| What | Why / status |
|---|---|
| `flutter analyze`, `flutter test`, `flutter build apk` for V2.1 | **No Flutter SDK reachable here.** Every V2.1 screen is unverified until you run these. The first app version was analysed and tested on your machine earlier (no errors in `lib/`, 13 tests). `test/v21_core_test.dart` was written but could not be run (`flutter_test`); the same logic ran in the live harness. |
| Android UI tests, navigation, dropdowns on a device | Needs Flutter and a device |
| QR camera scanning, drawing viewer on a phone, file picker | Needs a device (server side QR / drawing pages are tested) |
| Real phones, several phones at once, real factory Wi-Fi, VPN | Not available |
| Network interruption / server restart on a phone | Tested only at the Dart-core level and by the server's idempotency tests |
| iOS build via Codemagic (`codemagic.yaml`, `tool/ci_patch.py`, `tool/ci_prepare.sh`) | Never run. YAML parsed with a YAML library; the patcher was run on synthetic files shaped like Flutter's templates (idempotent, correct edits), not on real `flutter create` output. |
| Windows (`start_server.bat`, `run_server.py` on Windows, `.ps1` scripts), macOS, Docker Compose, `install.sh` with the new system-Python fallback (syntax-checked only) | Never run for V2.1 (installer verified at V1) |
| Real customer Excel file, real DWG | Only a synthetic sheet built from a photo of the customer's annexure; DWG is not previewed |

## Defects found by testing and fixed during V2.1
The server could not be started without a virtual environment (`start.sh` / `start.ps1` / `install.sh` / service file all required `.venv`; nothing created `.env`, the database or ran migrations for you) - replaced by `run_server.py`; `test_system_health` failed on machines that already had a backup file - isolated;
Seed data still created `supervisor` / `worker` users (found by reading, fixed, re-run); cancelled tasks leaked back into "open" lists and quantity recalculation;
header synonyms missed "Cust Part No"; the Excel importer assumed the header on row 1; the progress form had no machine field though tasks carry a machine requirement;
the Sync screen did not show the four connection states; admins could not manage departments.
