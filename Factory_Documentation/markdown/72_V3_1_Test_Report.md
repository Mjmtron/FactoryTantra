# 72. Test report - V3.1.1 (executed on Ubuntu 24, Python 3.12, PostgreSQL 16)

## Server: `python -m pytest -q`  ->  **403 passed, 2 skipped, 0 failed** (3 min 52 s)
Baseline before any change: 357 passed, 1 skipped (the uploaded V3.1 build). New in this release: 46 tests.
Skipped: `test_console_e2e` (needs node + `npm install`), `test_unreadable_folder_is_reported` (the sandbox runs as root, which can read everything).

| Area (spec section) | Tests | File |
|---|---|---|
| Whole-order nesting / laser, individual part, mixed statuses, dependencies, dry run, idempotent replay, failures + atomic, max-active-task limit (1, 2) | 8 | `test_v31_order_flow.py` |
| Bending-excluded parts skipped (1, 4.5) | 1 | same |
| Handover context, next-stage routing (bending only where needed), eligibility, leave, auto-assign one owner (3) | 3 | same |
| Order-based XP, no duplicates, cap, fair split, cancelled, rework (2) | 5 | same |
| One QR per part not per piece, stable identity, other order = other code, 23 labels = 3 pages, PDF text, **QR decoded from the rendered PDF at 300 and 150 dpi + blur**, scan, legacy codes, duplicate decision (5) | 6 | same |
| Inspection append-only history, permissions, inspector by process, by label (5.7) | 2 | same |
| Order board / workspace, workload units (1.3, 9) | 2 | same |
| Migration 0016 round trip and upgrade with data | 2 | same |
| Drawing folders: register for order, duplicates / overlap / traversal / Windows path / file, approved roots + symlink, verify + rename + re-point, dead-share time-out, matching never chooses, order folder breaks ties, workers never see paths (6) | 8 (+1 skipped) | `test_v31_drawing_folders.py` |
| Excel: all 16 value spellings, 7 heading spellings, preview totals (50 / 18 / 32), ambiguity, missing column (all / none / manual / invalid), workflow integration (4) | 12 | `test_v31_excel_bending.py` |
| Regression: all 357 inherited tests | 357 | existing files |

**Existing tests changed (reviewed one by one, none deleted):** legacy XP suites (`test_awi_core`, `test_integration`, `test_production`, `test_skills`, `test_misc`, `test_staff`) pin the per-piece XP mode with the `legacy_xp` fixture; `test_excel.py` helper passes `bending_default: manual`; `test_misc` accepts the grouped `stage_progress` notice; the V3.1 "blank bending cell keeps" test now expects the V3.1.1 rule; `test_phase4` expects version 3.1.1 / head 0016. Two assignment suites needed a code change, not a test change: workload units and one-owner stickiness were restricted to whole-order processes.

## Spec items and how they were verified
1-3, 4, 5.2-5.7, 6, 7, 10, 11 (backend items 1-35): by the tests above. **28 "QR scan reliability after printing":** simulated (render + blur + OpenCV decode), not a physical print. **34 migration compatibility:** upgrade with data and downgrade/upgrade round trip. **35 regression:** full inherited suite.

## Flutter: NOT executed
`flutter pub get`, `flutter analyze`, `flutter test`, `flutter build apk --release` were **not run**: the Flutter SDK cannot be installed in this environment (engine artifacts are on a blocked host). Instead:
* every new / changed `.dart` file was parsed with the real Dart 3.14.1 parser (syntax OK) - this does not catch type errors or missing imports;
* `lib/features/team/preferences_screen.dart` was replaced byte-for-byte with the supplied code; its dependencies (`FormSpec`, `FieldSpec.displayLabel`, `runGuarded(..., success:)`, `Field(..., keyboard, error)`, `ErrorView`, `asMapList/asBool/asInt/asStr`, `errText`, `getPreferences/savePreferences`, `Palette`) were confirmed to exist with matching signatures; no compatibility edit was made;
* `test/v31_order_api_test.dart` was written (fake transport, request shapes) but not run.
Not tested at all: dashboard, whole-order update, handover notification, QR scanning, inspection and drawing screens, Excel preview and preferences screen **on a device or emulator**.

## Not tested
Real printer output, phone camera scanning, Windows UNC shares / Windows deployment, load beyond the inherited performance tests, real production data.
