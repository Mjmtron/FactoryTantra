# Feature Modification Guide

How to change each major feature. Paths are relative to the project folders (`Factory_Server/` and
`Android_Studio_Project/`). After any server code change run `python -m pytest` (needs a test database, see
`05_Developer_Notes`); after app changes run `flutter analyze` and `flutter test`.

**Golden rules**
0. New endpoints must use `Depends(get_db, scope="function")` for the database session (see Developer Notes) - otherwise the commit happens after the response is sent.
1. Business rules live in the **server** (`app/services/`). The phone never changes stock totals or production totals by itself.
2. Anything that is a *list of things the factory might change* (stages, materials, categories, roles, departments, machines)
   is **data in the database**, edited through the API/app - not code.
3. Database structure changes need an **Alembic migration** (section "Changing the database").

---

## A. Add a new manufacturing stage (e.g. Welding, Painting, Assembly)

**No code change needed.** Stages are rows in table `processes`.

- App: menu (top right) -> **Manufacturing stages** -> **NEW STAGE** (`lib/features/settings/workflow_screen.dart`).
  API: `POST /processes` (`app/api/catalog.py`, permission `workflow.configure`).
- Flags on the stage: `is_optional`/`is_default` (is it added automatically to *new* components?), `requires_machine`,
  `consumes_material` (this stage draws sheets from the reservation), `is_final` (its quantity counts as the component's
  finished quantity; if none flagged, the last enabled step is used), `complexity` (XP multiplier), `config` JSON
  (`{"flow": "piecewise"}` lets the next stage work on pieces the previous stage has already finished instead of waiting
  for the whole batch), and `department_ids` (which departments' administrators may manage it).
- **Existing components are not affected.** Each component has its own copy of its steps in `component_processes`. To add the
  new stage to an existing component: component sheet -> **Add stage** (`POST /components/{id}/workflow/steps`,
  `app/services/workflow.py::add_step`). Order is set by `default_sequence` or by `after_step_id`.
- Rename / reorder / disable: same screen (`PATCH /processes/{id}`, `PUT /processes/order`). Deleting is refused if any
  component uses the stage - disable it instead.
- Dependencies are automatic: a step may not progress until every earlier *enabled* step is completed (or an authorised user
  overrides: `POST /components/{id}/workflow/steps/{step}/override`, permission `workflow.override`). Every change is
  written to `workflow_history`.
- Test: `tests/test_production.py::test_adding_a_brand_new_process_needs_no_code_change`.

## B. Add a new inventory category

Table `inventory_categories`. API `POST /inventory-categories` (permission `system.configure`). Set `tracks_sheets=true`
only for sheet-type stock (needs material, thickness, length, width and is used for reservations). The app's *New item*
dialog lists categories automatically (`lib/features/inventory/inventory_screen.dart`). There is no screen to create a
category yet - use the API docs page (`/docs`) as the owner, or add a small dialog.

## C. Add a new material (e.g. Copper, Brass)

Table `materials` (`name`, `grade`, `density_g_cm3` - used to compute sheet weight). API `POST /materials`
(`system.configure`). No code change. (No create-material screen in the app yet; use `/docs`.)

## D. Add a new thickness

There is no thickness list to edit. Thickness is a number on an inventory item and on a component. To stock 1.5 mm
sheets: create an inventory item with `thickness_mm = 1.5`. Components with the same material and thickness will find it.

## E. Add a new employee role

Roles are data (`roles`, `role_permissions`). `POST /roles` with `name`, `rank` (0-99; users can only manage accounts
below their own rank) and `permissions` (codes from `GET /permissions`). The app's navigation is built from permissions, so a
custom role gets the right tabs automatically (`lib/features/home/home_shell.dart`). There is no role editor screen yet.

## F. Add a new department

App: **Team** tab -> *Add department* (owner and admin). API `POST /departments`, rename / deactivate `PATCH /departments/{id}`. To link stages to departments (so the department rules apply to those stages) use `PATCH /processes/{id}` with `department_ids` (API only for now).

## G. Add a new machine

App: **Team** -> **Machines** -> *MACHINE*. API `POST /machines` (`machines.write`). Status changes and fault reports open/close
`machine_downtime` records; a faulty machine blocks production entries assigned to it.

## H. Change production calculations

- Server rules: `app/services/production.py` - `update_progress` (validation, overproduction, rejection modes),
  `compute_status` (status from quantities), `recompute_component`.
- Effective targets with write-offs: `app/models/orders.py` - `ComponentProcess.effective_required` and `pending_qty`.
- App preview maths (UI only): `lib/core/util/progress_math.dart`. Keep it in step with the server; the server always wins.
- Material consumption: `_consume_material` in `production.py` and the estimate in `app/services/inventory.py::estimate_sheets`
  (area x quantity / (sheet area x nesting yield, default 0.75)).
- After changing: update `tests/test_production.py` and `tests/test_integration.py`.

## I. Change XP, levels, daily goal, achievements

- Formulas (pure functions): `app/services/xp.py` - `xp_for_update` (good pieces x complexity x quality x on-time bonus),
  `level_for_xp` (level n starts at `100*(n-1)^2` XP).
- Daily goal: `DAILY_GOAL_PIECES` in `app/api/dashboard.py`.
- Achievements: rows in `achievements` (defaults in `app/services/bootstrap.py::DEFAULT_ACHIEVEMENTS`); the unlock rules are in
  `_award` in `app/services/production.py`.
- The app shows whatever the server reports (`lib/features/employee/worker_home_screen.dart`). The level progress bar in
  the app repeats the `100*n^2` rule - change it there too if you change the formula.
- XP never changes production records; it is derived from validated logs.

## J. Modify order structures (add a field to orders/suborders/components)

1. Add the column in `app/models/orders.py`.
2. `alembic revision --autogenerate -m "describe"` and **review the file**: any NOT NULL column on an existing table needs a
   `server_default`, or the migration fails on a database that already has data.
3. Add the field to the Pydantic schema in `app/schemas/orders.py` and to the serializer (`comp_out` / `order_out`) in
   `app/api/orders.py`; include it in duplication (`duplicate_order`) and the importer if relevant (`app/services/importer.py`).
4. App: `lib/core/models/models.dart` (parse it) and the screen that shows/edits it
   (`lib/features/orders/*`).
5. Test: extend `tests/test_production.py` / add a test; run the whole suite.

## K. Add a new notification

Server: call `notify_users(db, [user_ids], kind, title, body, payload)` or
`notify_permission(db, "<permission>", kind, title, ...)` from `app/services/notify.py` inside the action that should trigger it
(it is saved, so missed ones sync later, and pushed over WebSocket after commit). App: add an icon for the new `kind` in
`_icon()` in `lib/features/alerts/notifications_screen.dart`. Time-based alerts belong in `app/services/deadlines.py`.

## L. Change dashboard layouts

Data: `app/api/dashboard.py` (`/dashboard/owner`, `/dashboard/progress?by=...`, `/me/stats`, `/leaderboard`).
Layout: `lib/features/owner/owner_dashboard_screen.dart` (owner) and `lib/features/employee/worker_home_screen.dart` (employee).
Reusable pieces: `lib/ui/widgets.dart` (`StatTile`, `SectionCard`, `GameBar`, `LevelBadge`). Colours and look: `lib/ui/theme.dart`.

## M. Modify permissions

- Catalogue and default grants: `app/core/permissions.py` (`ALL_PERMISSIONS`, `DEFAULT_ROLES`).
- **Important:** default grants are only applied when a role is first created. On an existing installation, change a role's
  permissions with `PUT /roles/{id}/permissions` (owner). A *new* permission code is added to the catalogue automatically at
  server start but is granted to nobody until you assign it.
- Protect a new endpoint with `Depends(require("some.permission"))` (`app/api/deps.py`). Show/hide UI with
  `app.can('some.permission')`.
- The owner role always keeps every permission and cannot be edited.

## N2. Job titles, automatic assignment and bonus XP

- **New job title:** no code - menu -> Job titles (`POST /job-titles`, table `job_titles`, stage links in `job_title_processes`, employee's title in `employees.job_title_id`).
- **Change how automatic assignment chooses:** `app/services/assignment.py` - `eligible_users` (who may do a stage: job title, else department) and the `min(...)` key in `plan_assignments`
  (`open tasks`, then `xp`, then `id`). Tests: `tests/test_staff.py` (`test_auto_assign_*`, `test_availability_beats_xp`). Assignment itself: `production.assign_unchecked`.
- **Switch automatic assignment of new tasks:** `app_settings` key `auto_assign_enabled` (`PUT /settings/auto-assign`); the hook is in `workflow.build_default_workflow` and `workflow.add_step`.
- **Bonus XP limits:** `AwardIn` in `app/schemas/auth.py` (1-10000) and `award_xp` in `app/api/users.py`; ledger table `xp_awards` (append-only).
- **Employee profile contents:** `worker_profile` in `app/api/users.py` (server) and `lib/features/team/worker_profile_screen.dart` (page).
- **Excel bulk update rules:** `run_update` in `app/services/importer.py`; shared quantity rules in `app/services/components.py`.

## N. Add a new report

1. Write a builder in `app/services/reports.py` returning `{"title", "columns", "rows"}`.
2. Register it in the `BUILDERS` dict (the name becomes the URL: `/reports/<name>`; JSON/Excel/PDF come for free).
3. App: add `<name>: 'Title'` to `_titles` in `lib/features/reports/reports_screen.dart`.
4. Test: add the name to the parametrized list in `tests/test_misc.py::test_every_report_in_every_format`.

## O. Add a new API endpoint end to end

Model/migration -> schema (`app/schemas`) -> router function in `app/api/<area>.py` with `Depends(require(...))` ->
business logic in `app/services/` (keep routers thin) -> test -> regenerate docs (`python -m scripts.gen_docs docs/generated`)
-> app: parse in `models.dart`, call via `app.api` (`lib/core/network/api_client.dart`), show in a screen wrapped in `AsyncView`
(it reloads automatically when the server pushes a change).

## Changing the database (migrations)

```bash
alembic revision --autogenerate -m "short description"   # creates migrations/versions/NNNN_short_description.py
# open the file and check it; add server_default for NOT NULL columns on existing tables
alembic upgrade head                                      # apply
alembic downgrade -1                                      # undo the last one if needed
```
The test suite builds its database from the migrations, so a broken migration fails the tests.


## V2.3 recipes
| I want to... | Change |
|---|---|
| Add an error class for corrections | `ERROR_CLASSES` in `app/services/corrections.py` (set the second value `True` if it is external); the app loads the list from `/corrections/error-classes`; add the code to `externalCauses` in `lib/core/v23/awi_rules.dart` if external |
| Add a measured badge | Add it to `ACHIEVEMENTS` in `app/services/performance.py` and a rule in `evaluate_achievements`; it is inserted at the next start |
| Change anomaly thresholds | Constants at the top of `app/services/anomaly.py` |
| Change skill bands / cap | `LEVELS`, `AUTO_CAP` in `app/services/skills.py` and `skillLevel` in `awi_rules.dart` |
| Add an XP factor | `FACTORS`, `DEFAULT_CONFIG["weights"]` and `compute_xp` in `xp_engine.py` (weights must still total 100), then the weight list in `xp_settings_screen.dart` |
| Change standard time or complexity of a process | No code: `PATCH /processes/{id}` or the Manufacturing stages screen |
