# V2.2 changes (migration 0008 - additive, no data is changed or deleted by the upgrade)

Update: back up, replace the server files, `alembic upgrade head` (the launcher does it), restart. The app ZIP is updated together with this one.

## Fixed
* **"setState() callback argument returned a Future" red box on Mark all read / pull-to-refresh** - Flutter bug in `AsyncView._refresh`
  (an arrow function returned the Future). Fixed in the app. The server endpoint now also answers `200 {"updated": n}` instead of an empty 204.
* **"BOTTOM OVERFLOWED BY 8.5 PIXELS" and clipped text** on the Home tab / employee profile: fixed-ratio grids replaced by content-sized `StatGrid`,
  stat values scale down, dropdowns use `isExpanded` (profile-edit dialogs), task-card header wraps.
* **Auto-assignment ignored default tasks**: an administrator-set default task (primary / secondary / other) now makes the employee eligible for that stage
  (job-title eligibility is unchanged; department fallback only when nobody else matches). Logged-out, never-logged-in, Working, On break and Unavailable employees are
  assigned normally (the task waits on their list); only **On leave**, the per-employee automatic switch and the maximum-active-tasks cap exclude someone.
  Waiting tasks are assigned immediately when the owner turns the switch on or when default tasks / job title / department / leave status change.
  (Self-claiming still refuses On leave and Unavailable.)

## New
* **Notifications**: delete one, clear read ones; senders can list sent messages, **edit** them (everyone sees the new text + "edited") or **unsend** them.
* **XP**: the owner earns no XP / level / rank / streak and is hidden from leaderboards. Administrators earn XP for assigning a task (+5) and for manual stock updates (+3), capped at 150 / day.
* **Remove**: wrong / completed / cancelled orders (erased when nothing references them, otherwise archived and restorable), departments (people + machines detached),
  machines (erased or retired), stock items (written off through the ledger, then erased or archived; re-adding the same spec revives the row).
* **"Working" clears itself** when the employee's last open task is completed; tapping the Working chip again clears it by hand.
* **Weekly clean-up** (`services/retention.py`): old notifications, audit rows, login sessions, stale Excel-import data, orphan upload files and surplus backups are removed; VACUUM runs afterwards.
  Owner: `GET /system/retention`, `POST /system/retention/run?dry_run=true`. CLI: `python -m scripts.cleanup [--dry-run]`. Settings: `RETENTION_*` in `.env`.
  Production logs, stock ledger, workflow history, XP awards, orders, components and users are never touched.

## Tests
`python -m pytest -q` -> 187 passed (163 earlier + 24 in `tests/test_v22.py`; one earlier test changed because default tasks now grant eligibility).
