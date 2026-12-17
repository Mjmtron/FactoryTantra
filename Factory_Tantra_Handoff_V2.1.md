# Factory Tantra V2.1 - Handoff for a New Chat

Paste this file (or attach it) at the start of a new chat, together with the three ZIPs
(`Factory_Server.zip`, `Factory_Android_Studio_Project.zip`, `Factory_Documentation.zip`) and, if you have it, the output of `flutter analyze`.
It captures what exists, what was verified, what was NOT, the decisions made, the rules that must not be broken, and how to rebuild the working environment.

---

## 1. Project in one paragraph
**Factory Tantra** is a self-hosted factory management system for a sheet-metal / laser-cutting factory, built for **Mike** (Android Studio / Kotlin background; here Flutter).
A **FastAPI + PostgreSQL server** on the factory computer is the single source of truth; a **Flutter app** (Android, iOS via Codemagic) is used by **owner, admin, employee**.
No cloud, no subscriptions (the only unavoidable paid item is Apple's developer membership if iPhones are used). Game-style dark UI (XP, levels, streaks).
Mike's rule: **honest testing - never claim something works unless it ran.** He wants complete deliverables as ZIPs, not snippets.

## 2. Deliverables (V2.1) and where things are
| ZIP | Content |
|---|---|
| `Factory_Server.zip` | 115 files. FastAPI app (`app/api`, `services`, `models`, `schemas`), Alembic migrations 0001-0007, scripts, Docker, `seed/`, 163 tests, `CHANGELOG_V2.1.md` |
| `Factory_Android_Studio_Project.zip` | 76 files. Flutter `lib/` (62 Dart files), `test/`, `tool/` (bootstrap, `verify_core.dart`, `verify_v21.dart`, `ci_prepare.sh`, `ci_patch.py`), `codemagic.yaml`, `.gitignore`, README. `android/` + `ios/` are generated, not stored. |
| `Factory_Documentation.zip` | 31 guides x (Markdown, PDF, DOCX), `diagrams/` (ER, architecture, openapi.json). Guide 23 = developer notes, 26 = testing report, 29 = delivery report, 31 = iOS via Codemagic |

Test-user / demo data: owner `owner` / `Owner@12345` (created by `scripts.create_owner`), demo logins password `Demo@12345` (`admin1`, `sup_laser`, `designer1`, `laser1`, ...). Local project path of Mike: `C:\Users\meena\Desktop\work\Android_Studio_Project\Android_Studio_Project`.

## 3. Architecture (short)
- Server layers: `app/api` (HTTP + permissions) -> `app/services` (business rules) -> `app/models` -> PostgreSQL. **41 tables**, 152 endpoints.
- App layers: `lib/core` (pure Dart, no Flutter imports: API client, models, offline queue, sync engine, `core/forms`, `core/v21`) -> `lib/data` -> `lib/state/app_state.dart` -> `lib/features/*`, `lib/ui/*`.
- Hierarchy: Order = `orders`; Product = `suborders`; Sub-product = `components` (**`components.id` = permanent Component ID**); Process = `component_processes`; Task = a step assigned to an employee.
- Ledgers append-only via DB triggers: `inventory_transactions`, `production_logs`, `workflow_history`, `xp_awards`.
- Offline: only production entries (start / progress / issue) are queued on the phone (`client_op_id`) and replayed via `POST /sync/batch`. Inventory, claiming, orders, Excel, admin actions need a live connection by design.
- Auth: JWT access 30 min + refresh 14 days bound to a server session; 5 failed logins lock 15 min.

## 4. What V2.1 added (all on the server unless stated)
- **Three roles only** (owner 100 / admin 80 / employee 10). Migration 0004 converted supervisors to employees in place; `worker` renamed `employee`. Admin cannot touch owner / other admins.
- Employee **preferences** (primary / secondary / other process, max active tasks, auto-assign on/off), **availability** (available, working, on_break, on_leave, unavailable), **atomic claiming** (`GET /tasks/available`, `POST /tasks/{id}/claim`),
  new **assignment engine** (`services/assignment.py`: workload minutes + count + availability - preference bonus; preferences never grant eligibility; urgent tasks ignore them; XP only tie-break),
  cancel (reason, refused after production), reschedule, per-task history, owner `GET /audit`.
- **Sheet inventory**: material (family + grade) -> thickness -> size, mm / kg; predefined SS 304/316, MS, Aluminium, Copper, Brass, GI with ranges; sheet sizes 4x8 ft = 2438.4x1219.2 mm, 5x10 ft = 3048x1524 mm; custom sizes;
  `materials.configure` permission (owner + admin); stock / issue / return / adjust endpoints under `/sheet-inventory`; ledger kinds extended; department / order / component / purpose / supplier traceability; consumption reports.
- **Excel sync** (`services/excel_sync.py`, `api/excel.py`): inspect -> preview (writes nothing) -> decisions -> approve (all-or-nothing) / reject; matching by Component ID, then part number in sub-order (else drawing number when no part-number column); never by similar name;
  ambiguous / duplicate / error rows; quantity rules (completed never reset; below-completed needs decision); spec change after start needs approval; old specs in `component_revisions`; missing components never deleted (keep / review / cancel with reason / move);
  stale-preview guard; revision history; compare; original file stored; .xlsx / .xls / .csv; header-row detection + `Project : 9082` title lines; column mapping; `order_id` form field for revisions; **bulk editor** `/bulk-edit/preview|apply`.
- **Process templates** (`/process-templates`; template copied at component creation; must end in a final stage; sample "MS Fabricated Product"), **order tree + dashboard**, **QR** (`TANTRA:C:<id>`), **drawing pages** (PDF only, via PyMuPDF), **rework list**, **System Health** (owner), owner switch **require machine** (`/settings/require-machine`, default off),
  reports (department-production, employee-performance-detail, bottlenecks, rejection-report, material-shortages, component-progress, consumption-by-department/order/component, inventory-movement), admins manage departments.
- **App (written, NOT compiled)**: Available-tasks tab + claim, availability card, preferences screen, form system (`core/forms`: validation, drafts in SharedPreferences, duplicate-submit guard, server field errors) used by the progress sheet (with machine selector) and stock forms,
  sheet inventory screens, Excel sync screen, order structure screen (+ dashboard, QR), scan screen + component page (`mobile_scanner`), drawing viewer, System Health screen, Sync screen showing the four connection states.
- **iOS**: `codemagic.yaml` (workflows `check-and-android` and `ios-testflight`), `tool/ci_prepare.sh`, `tool/ci_patch.py`. Guide `31_iOS_App_with_Codemagic`. Never run.

## 5. Verification status - be precise
**Verified by running** (build sandbox: Ubuntu 24, Python 3.12, PostgreSQL 16, Dart 3.14):
- `run_server.py` start-up scenarios on a fresh extraction of the ZIP with system Python (see section 9).
- `python -m pytest -q` -> **163 passed** (also from a freshly extracted `Factory_Server.zip`).
- Dart live harnesses against the running server on fresh demo data: `tool/verify_core.dart` **41/41**, `tool/verify_v21.dart` **47/47**.
- `dart analyze lib/core tool/verify_v21.dart` -> no issues.
- Migrations base -> head -> down -> up; data-preserving upgrade tests for 0004 / 0005 / 0006; backup -> destroy -> restore (same counts, revision 0007).
**NOT verified:**
- **`flutter analyze`, `flutter test`, APK build for all V2.1 screens** (no Flutter SDK reachable in the sandbox; pub.dev / Google hosts blocked). Expect small compile fixes. Files: `lib/features/{worker/available_tasks_screen,worker/availability_card,worker/progress_sheet,team/preferences_screen,inventory/stock_home_screen,inventory/sheet_inventory_screen,orders/excel_sync_screen,orders/order_structure_screen,orders/scan_screen,orders/drawing_viewer_screen,owner/system_health_screen,settings/sync_status_screen}`, small edits in `home_shell`, `more_menu`, `orders_screen`, `order_detail_screen`, `attachments_sheet`, `worker_profile_screen`, `worker_home_screen`, `ui/widgets.dart` (`Field.error/onChanged`), `core/models/models.dart` (`TaskItem` machine fields), `state/app_state.dart` (`drafts`).
- Known uncertainty to check first: `DropdownButtonFormField(value:)` deprecation on new Flutter (info only), `mobile_scanner ^5.2.3` API, `Color.withOpacity` deprecation.
- `test/v21_core_test.dart` (flutter_test) never run. Real phones, camera, VPN, Windows `.ps1`, Docker, Linux installer re-run for V2.1, iOS/Codemagic build, real customer Excel / .xls.

## 6. Rules that must not be broken
1. Always `Depends(get_db, scope="function")` (never plain `Depends(get_db)`): the default scope commits after the response is sent. Guarded by `tests/test_live_consistency.py`.
2. Stock only changes through `services/inventory.py::post_transaction` (row lock + ledger row). Never patch quantities.
3. `flush()` before `db.refresh()` in a request (autoflush off).
4. New NOT NULL columns on existing tables need a `server_default`.
5. `with_for_update(of=Model)` when the model has nullable joined relationships.
6. Role defaults apply only on first creation; later owner edits never overwritten; new permissions need a one-time grant (`grants_v4` tasks.claim, `grants_v5` materials.configure).
7. `lib/core` stays free of Flutter imports (analysed / run with plain Dart).
8. Never reset the database or delete production history; migrations additive; corrections are new ledger rows.
9. Do not claim a test passed unless it ran. State verified vs not verified.

## 7. Decisions already made (do not re-ask)
- Product/sub-product hierarchy maps onto the existing suborders/components (no data moved).
- One order per Excel file; default sub-order `<order>-1`; drawing number is the identity when no part-number column; the trailing letter in numbers like `9082A.401.001.134A` is NOT parsed as a revision (customer sheet seen: columns SL No, Description, MOC, Drawing No, Qty, UOM, Remark; the real file will have only the table, no handwriting; order number typed at upload or picked).
- Cancelling a component that has production is allowed (history kept, unstarted steps cancelled). Preferences are ranking only.
- DWG not previewed (PDF only). Bulk editor, template editor, material/size config, new report screens, rework screen: **server done, no app screen yet**. Attendance/shifts not built.
- iOS via Codemagic + TestFlight needs an Apple Developer membership (paid); Android works without it.

## 8. Immediate next steps
1. Mike runs `flutter analyze` and `flutter test` (or runs the Codemagic `check-and-android` workflow) and pastes the output -> fix compile issues in the V2.1 screens.
2. `flutter build apk --release`, pilot with one department on 2-3 phones; set `std_minutes_per_piece` per process; link job titles to stages; try an Excel revision round-trip on the real customer file.
3. Build the missing app screens (bulk editor, template editor, material/size config, reports, rework). Optional: attendance/shifts.
4. iOS: follow guide 31 if iPhones are needed. Later: HTTPS (Caddy), WireGuard, off-machine nightly backup copy.

## 9. How to run things
**Server start-up (fixed after a report that it would not start):** `python run_server.py` (Windows: double-click `start_server.bat`; Linux: `./start_server.sh`). Plain system Python, **no venv needed**: it installs packages, creates `.env`,
the PostgreSQL user + database (asks for the `postgres` admin password once, or `--admin-url`), applies migrations (backs up an existing DB first), creates the owner, starts uvicorn. `--check` = diagnose only.
Tested on a clean machine, an old revision-0003 database with a supervisor, wrong password, port in use, no admin access; **not tested on Windows / macOS**. Runtime packages: `requirements.txt` (tests: `requirements-dev.txt`; fallback `requirements-flex.txt`).
```bash
# Server (older / service installers)
./scripts/install.sh --owner-user owner --owner-name "Name" --service       # Linux installer (verified at V1, not re-run for V2.1)
alembic upgrade head                      # after updating code (migrations 0004-0007) - BACK UP FIRST
python -m scripts.create_owner --username owner --full-name "Owner" --password '...'
python -m seed.sample_data                # optional demo data (password Demo@12345)
python -m pytest -q                       # needs DB factory_tantra_test (user tantra / tantra_dev_pw, SUPERUSER)
python -m scripts.backup ; python -m scripts.restore <zip> --yes
python -m scripts.gen_docs <outdir>       # ER, architecture, API reference from the code
# App (Windows PowerShell)
powershell -ExecutionPolicy Bypass -File .\tool\bootstrap.ps1
flutter analyze ; flutter test ; flutter run ; flutter build apk --release
dart run tool/verify_core.dart http://SERVER:8000 ; dart run tool/verify_v21.dart http://SERVER:8000   # need freshly seeded data
```

## 10. Rebuilding the assistant's sandbox (it may not persist)
- PostgreSQL: `apt-get update && apt-get install -y postgresql`; start with `pg_ctlcluster 16 main start` (it STOPS between tool calls - restart and loop on `pg_isready` first).
  `CREATE USER tantra WITH PASSWORD 'tantra_dev_pw' SUPERUSER; CREATE DATABASE factory_tantra OWNER tantra; CREATE DATABASE factory_tantra_test OWNER tantra;`
- Python deps: `pip install -r requirements-dev.txt` (runtime + pytest, httpx, xlwt; a venv is optional - `run_server.py` works with system Python). Docs: `apt install pandoc graphviz`, `pip install weasyprint pyyaml zstandard`.
- Dart SDK 3.14 from conda-forge: download `https://conda.anaconda.org/conda-forge/linux-64/dart-sdk-3.14.0-hfc2019e_0.conda`, unzip, decompress `pkg-*.tar.zst` with Python `zstandard`, copy to `/opt/dart`, `echo 3.14.0 > /opt/dart/version`.
  Run harnesses with `dart --packages=.dart_tool/package_config.json tool/verify_v21.dart URL` after writing `.dart_tool/package_config.json` = `{"configVersion":2,"packages":[{"name":"factory_tantra","rootUri":"../","packageUri":"lib/","languageVersion":"3.3"}]}`.
  `dart format -o none lib` is a cheap syntax check for Flutter files (it cannot type-check them). Delete `.dart_tool` before zipping.
- Shell is `sh` (no `[[`, no brace expansion); background processes die between calls: start PostgreSQL + `uvicorn` in the SAME command as the client that uses them.
- Helper scripts used (recreate): `runtests.sh` (start PG, run pytest), `fresh.sh` (drop schema, `alembic upgrade head`, create owner, seed demo), `live.sh` (start PG + uvicorn, run a Dart harness, kill uvicorn):
```sh
#!/bin/sh
# restart PostgreSQL if needed, then run pytest with the given args
pg_isready -q || { pg_ctlcluster 16 main start 2>/dev/null; for i in 1 2 3 4 5 6 7 8 9 10; do pg_isready -q && break; sleep 1; done; }
cd /home/claude/work/Factory_Server/Factory_Server && . /home/claude/venv/bin/activate && python -m pytest -q "$@" 2>&1 | grep -E "^FAILED|^E  |passed|failed|\.py:[0-9]+:" | head -${LINES_MAX:-30}
#!/bin/sh
pg_isready -q || { pg_ctlcluster 16 main start 2>/dev/null; for i in 1 2 3 4 5 6 7 8 9 10; do pg_isready -q && break; sleep 1; done; }
cd /home/claude/work/Factory_Server/Factory_Server && . /home/claude/venv/bin/activate
su postgres -c "psql -d factory_tantra -c 'DROP SCHEMA public CASCADE; CREATE SCHEMA public;'" >/dev/null 2>&1
alembic upgrade head >/dev/null 2>&1
python -m scripts.create_owner --username owner --full-name "Factory Owner" --password 'Owner@12345' >/dev/null 2>&1
python -m seed.sample_data >/dev/null 2>&1
#!/bin/sh
# start PostgreSQL + the server, run a Dart harness against it, stop the server
pg_isready -q || { pg_ctlcluster 16 main start 2>/dev/null; for i in 1 2 3 4 5 6 7 8 9 10; do pg_isready -q && break; sleep 1; done; }
cd /home/claude/work/Factory_Server/Factory_Server && . /home/claude/venv/bin/activate
nohup uvicorn app.main:app --host 127.0.0.1 --port 8000 >/tmp/uvicorn.log 2>&1 &
UV=$!
for i in 1 2 3 4 5 6 7 8 9 10 11 12; do curl -s http://127.0.0.1:8000/health >/dev/null && break; sleep 1; done
cd /home/claude/work/Android_Studio_Project/Android_Studio_Project
export PATH=/opt/dart/bin:$PATH
timeout 250 dart --packages=.dart_tool/package_config.json "$@" 2>&1 | tail -${LINES_MAX:-80}
kill $UV 2>/dev/null
```
- Dev DB config default: `postgresql+psycopg://tantra:tantra_dev_pw@localhost:5432/factory_tantra`. If you edit an already-applied migration, drop and recreate the test DB schema before running tests.

## 11. Where to look first in a new chat
`Factory_Documentation/markdown/00_START_HERE.md`, `23_Developer_Notes.md` (patterns, where things live), `26_Testing_Report.md`, `28_Known_Limitations_and_Roadmap.md`, `Factory_Server/CHANGELOG_V2.1.md`.
Original specification (the long V2.1 prompt) required exactly three deliverables with direct downloads; a fourth item (this handoff) is separate.
