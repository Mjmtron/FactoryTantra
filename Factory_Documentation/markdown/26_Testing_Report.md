# Testing Report (V2.1)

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
