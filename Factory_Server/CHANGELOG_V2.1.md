# Factory Tantra server - V2.1 (in progress)

## Phase 1 (done, tested)
- Exactly three roles: owner / admin / employee. Migration 0004 converts every supervisor account to employee in place
  (same user id, department, job title, tasks, production history, XP), renames the `worker` role to `employee`, drops the
  supervisor role and its grants, and writes one `user.role_migrated` audit row per converted account. Downgrade keeps
  converted accounts as employees.
- Employee: availability (available / working / on_break / on_leave / unavailable), automatic-assignment on/off, maximum
  active tasks, default task preferences (one primary, one secondary, any number of "other" processes).
  `GET/PUT /users/{id}/preferences`, `PUT /users/{id}/availability`. Employees may set their own availability except
  On Leave (admin only). Preferred workstation reuses the existing `employees.workstation` column.
- Self-service claiming: `GET /tasks/available`, `POST /tasks/{id}/claim`. Atomic (user row lock then task row lock);
  checks eligibility, availability, maximum active tasks and upstream readiness. New permission `tasks.claim`
  (granted once to employee + admin roles by `grants_v4`).
- Assignment engine rewritten (`app/services/assignment.py`, weights documented at the top): workload in estimated minutes
  (`processes.std_minutes_per_piece`, editable per process), open-task count, availability, maximum active tasks,
  preferences (ranking only - never grant eligibility; ignored for urgent priority-1 tasks), XP only as a tie-break.
- Admin/owner: `POST /tasks/{id}/cancel` (reason required, refused once production exists), `PATCH /tasks/{id}/schedule`
  (priority / deadline), reassignment audit now records the previous assignee. `GET /tasks/{id}/history`,
  owner-only `GET /audit`.

## Phase 2 (done, tested): sheet inventory + department consumption
- Migration 0005 (additive, existing ledger untouched): `materials.family/min_thickness_mm/max_thickness_mm`,
  `material_thicknesses`, `sheet_sizes`, and ledger columns `department_id, employee_id, order_id, component_id, purpose,
  supplier, purchase_reference`.
- A Material row is one MATERIAL+GRADE spec. Predefined (idempotent seed, never overwrites owner edits): SS 304/316
  (0.1-20 mm), MS (0.5-25), Aluminium (0.1-12), Copper/Brass/GI (0.5-6), with density and a configurable thickness list;
  sheet sizes 4x8 ft (2438.4x1219.2 mm) and 5x10 ft (3048x1524 mm); custom sizes always allowed.
- New permission `materials.configure` (owner + admin). `GET /sheet-inventory/specs` feeds the form dropdowns.
- `POST /sheet-inventory/stock` (ADD SHEET STOCK; thickness must be inside the spec range; one row per
  spec+size+location), `GET /sheet-inventory` (grouped by material, filters, area/weight/reserved/damaged/available),
  `POST /sheet-inventory/issue|return`, `POST /sheet-inventory/{id}/adjust` (new ledger row, reason mandatory).
- Ledger vocabulary extended: purchase, receipt, issue, consume, return, damage, adjust_in/out, transfer. Production
  consumption now records department/order/component automatically.
- Reports: consumption-by-department / -order / -component, inventory-movement (JSON, XLSX, PDF).
- Rule: record a sheet either as an ISSUE to a department or as production CONSUMPTION, not both.

## Phase 3 (done, tested): Excel synchronisation + bulk editor
- Migration 0006 (additive): component `part_number, description, drawing_revision, sheet_length_mm, sheet_width_mm,
  lifecycle (active/review/cancelled), lifecycle_reason`; unique part number per sub-order; `excel_import_sessions`,
  `excel_import_changes`, `component_revisions`. The internal Component ID is the existing primary key and never changes.
- Flow: `POST /excel/inspect` (headers + suggested column mapping) -> `POST /excel/preview` (writes NOTHING to orders;
  stores the original file, sha256 and every detected change) -> admin decisions -> `POST /excel/sessions/{id}/approve`
  (one transaction, all-or-nothing) or `/reject`. XLSX, XLS and CSV; template at `GET /excel/template`.
- Matching: Component ID, then customer part number within the sub-order; optional explicit `drawing_name` rule.
  Similar names are never merged: no-part-number rows with an existing same name, or a part number found in another
  sub-order, are AMBIGUOUS and need a decision (new / skip / link to a listed component). Duplicates block approval.
- Preview categories: new, updated, unchanged, missing, duplicate, ambiguous, error, with counts for quantity, material,
  grade, thickness, sheet-size and drawing changes.
- Rules: completed production is never reset (100 required/40 done -> 150 gives 110 pending); quantity below completed
  needs an explicit decision (set to completed / skip); a specification change after manufacturing started or material
  issued needs explicit approval and lists the affected processes; old specs are saved in `component_revisions`;
  reservations are released when the spec changes. Missing components are never deleted: keep (default) / review /
  cancel with reason / move to another sub-order. A cancelled component that reappears must be reactivated explicitly.
- Stale-preview guard (409 if a component changed after the preview), double-approval guard, revision numbers per order,
  revision history, file download, and `GET /excel/compare?a=&b=` between two uploads.
- Bulk editor: `POST /bulk-edit/preview|apply` (quantity, material, thickness, sheet size, drawing, description for many
  components) using exactly the same rules; preview shows affected records.
- Cancelled components are excluded from order completion.
- Real customer layouts (annexure sheets): the header row is auto-detected below title lines; `Project : 9082` style lines
  are read as sheet info and give the order number (or type it in the upload form: `order_number`, `default_suborder`;
  default sub-order is `<order>-1`). With no Part Number column the DRAWING NUMBER is the part's identity (the whole
  string, so `...134A` and `...134B` stay different parts). Headers MOC -> Material, Description -> Part Name,
  Remark -> Description are recognised. Missing thickness / sheet size is a warning, not an error.

## Phase 4 (done, tested): templates, structure, QR, drawings, health, reports
- Migration 0007: `process_templates`, `process_template_steps`; component creation / Excel import can copy a template; seed adds Welding, Grinding, Painting,
  Inspection (optional processes) and the sample template "MS Fabricated Product". A template must end in a final stage.
- `GET /orders/{id}/tree` (search, status filter, lazy process expansion, completed processes grouped), `GET /orders/{id}/dashboard`.
- QR: `GET /components/{id}/qr.png`, `GET /scan?code=TANTRA:C:<id>`; drawings: `GET /drawings/{id}/info|page/{n}.png` (zoom, rotate, thumbnails; PDF only).
- `GET /rework`; `GET /system/health` (owner); owner switch `/settings/require-machine` (default off) enforced on production entries and exposed as `machine_required`.
- Reports: department-production, employee-performance-detail, bottlenecks (capacity based), rejection-report, material-shortages, component-progress.
- Admins can create / rename / deactivate departments. Seed data and docs generator updated for the three roles.

## Server launcher (fix: "server not starting")
- `run_server.py` (+ `start_server.bat`, `start_server.sh`): works with system Python, no venv. Installs missing packages (retries for externally-managed Pythons, falls back to
  `requirements-flex.txt`), creates `.env` (random secret / DB password), creates the PostgreSQL user + database (admin password asked once or `--admin-url`), applies migrations
  (backs up an existing database first), creates the owner, starts uvicorn and prints the phone address. `--check` diagnoses only.
- `requirements.txt` is runtime only; tests need `requirements-dev.txt`. `scripts/start.sh|ps1`, `install.sh|ps1`, `backup.ps1`, `restore.ps1` and the systemd unit no longer require `.venv`.
- Start-up errors for an unreachable database or missing tables now say what to do. `create_owner` is importable (`create_owner()`, `owner_exists()`).
- Test `test_system_health` no longer depends on the real `storage/backups` folder.

## Not yet done
See the delivery report in the chat: product hierarchy UI, process templates, sheet-inventory redesign, department
consumption, Excel preview/approval/revisions, bulk editor, QR, drawing viewer, system-health API, reports, the whole
Flutter side, and the rewritten documentation set.

## Tests
`python -m pytest -q` -> 163 passed (the original 93 adapted to three roles + 70 new: test_v21 17, test_sheets 14, test_excel 26, test_phase4 13 and parametrised cases).
