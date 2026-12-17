# Developer Notes

## Rules that must not be broken (learned the hard way)
1. **Always `Depends(get_db, scope="function")`**, never plain `Depends(get_db)`. The default scope commits *after* the response is sent
   (stale reads, failed commits reported as success). Guarded by `tests/test_live_consistency.py`. Never mix scopes.
2. Stock totals change **only** through `services/inventory.py::post_transaction` (row lock + ledger row). Never patch quantities.
3. After assigning inside a request, **flush** before `db.refresh()` (autoflush is off).
4. New NOT NULL columns on existing tables need a `server_default` in the migration.
5. Use `with_for_update(of=Model)` when the model has nullable joined relationships.
6. Role defaults apply only on first creation; `seed_defaults` syncs the owner role to all permissions and does one-time grants
   (`grants_v3`, `grants_v4` = tasks.claim, `grants_v5` = materials.configure). Later owner edits are never overwritten.
7. `lib/core` must stay free of Flutter imports (it is analysed and run with plain Dart).
8. **Do not claim something works unless it ran.**
9. Ledgers are append-only (triggers). Corrections are new rows.
10. Component Id (`components.id`) is the permanent identity; never reuse or renumber it.

## Run the server (no venv needed)
`python run_server.py` (see `04_Server_Installation_Guide` section 0; `--check` diagnoses). It is plain Python with the standard library until packages are installed, so it can bootstrap itself.

## Run the tests
```bash
sudo -u postgres psql -c "CREATE USER tantra WITH PASSWORD 'tantra_dev_pw' SUPERUSER;"
sudo -u postgres psql -c "CREATE DATABASE factory_tantra_test OWNER tantra;"
python -m pip install -r requirements-dev.txt   # pytest, httpx, xlwt (runtime packages come from requirements.txt)
python -m pytest -q                       # 163 tests, about 1 minute; migrates the test DB base -> head itself
```
If you change a migration that was already applied to the test database, drop and recreate its schema first
(`DROP SCHEMA public CASCADE; CREATE SCHEMA public;`) - the session fixture downgrades with the NEW downgrade code.

## Live checks of the Dart core
```bash
# fresh dev database, owner + demo data, server running
alembic upgrade head
python -m scripts.create_owner --username owner --full-name "Factory Owner" --password 'Owner@12345'
python -m seed.sample_data                       # demo password Demo@12345
uvicorn app.main:app --port 8000
dart run tool/verify_core.dart http://127.0.0.1:8000     # 41 checks (original)
dart run tool/verify_v21.dart  http://127.0.0.1:8000     # 47 checks (V2.1)
```
Both need **freshly seeded data** (stock and order numbers are asserted).

## Where things live
| Topic | Server | App |
|---|---|---|
| Production rules | `services/production.py` | `core/util/progress_math.dart` (preview only) |
| Inventory engine | `services/inventory.py`, `services/sheets.py`, `api/sheets.py` | `features/inventory/*` |
| Workflow / templates | `services/workflow.py`, `api/templates.py` | `features/settings/workflow_screen.dart` |
| Assignment + claiming | `services/assignment.py`, `api/production.py`, `api/employees.py` | `features/worker/available_tasks_screen.dart`, `features/team/preferences_screen.dart` |
| Excel sync | `services/excel_sync.py`, `api/excel.py` | `core/v21/excel_decisions.dart`, `features/orders/excel_sync_screen.dart` |
| Tree / dashboard / QR / drawings / health | `api/insights.py` | `features/orders/*`, `features/owner/system_health_screen.dart` |
| Reports | `services/reports.py` (BUILDERS registry) | reports screen |
| Forms / drafts | - | `core/forms/*`, `data/prefs_draft_store.dart` |
| Offline sync | `api/production.py` (`/sync/*`) | `core/sync/*`, `data/sqlite_store.dart` |
| Docs generator | `scripts/gen_docs.py` (ER, architecture, API reference from the code) | - |

## How to add things (patterns)
- **A new endpoint**: put the rule in `services/`, the route in `api/` with `Depends(require("perm"))`, a schema in `schemas/`, register the router in `app/main.py`,
  add the module name to `ROUTERS` in `scripts/gen_docs.py`, write a test.
- **A new table / column**: change the model, write an Alembic migration (additive, `server_default` for NOT NULL), add a data-preserving migration test
  (see `test_migration_0005/0006`).
- **A new permission**: add to `ALL_PERMISSIONS`; fresh installs get it by role defaults; existing installs need a one-time grant (see `grants_v4` in `bootstrap.py`).
- **A new report**: write a builder `fn(db, d_from, d_to, company_id, department_id) -> {"title","columns","rows"}` and register it in `BUILDERS`; JSON / XLSX / PDF come for free.
- **A new form in the app**: define a `FormSpec`, use `SubmitController` (validation, draft, duplicate guard, server field errors), show `errors[key]` through `Field(error:)`.
- **Tune assignment**: the weights are constants at the top of `services/assignment.py`.

## Environment quirks (sandbox where V2.1 was built)
No Flutter SDK / Android SDK reachable; Dart SDK 3.14 from conda-forge was used for the pure-Dart code. PostgreSQL stops between tool calls
(restart + `pg_isready` loop first). Documents are rebuilt with pandoc + WeasyPrint; diagrams with graphviz (`python -m scripts.gen_docs`).

## Single-process limitation
The WebSocket hub and login rate-limit counters are in memory: run **one** uvicorn worker unless you add a shared broker.
