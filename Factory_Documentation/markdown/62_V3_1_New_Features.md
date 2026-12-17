# 62. Factory Tantra V3.1 - New features (order flow release)

Server version **3.1.1**, database head **0016**. Nothing was rebuilt: the existing FastAPI / PostgreSQL / SQLAlchemy / Alembic / Flutter
architecture, the XP ledger, the notification system, QR scanning and the Drawing Vault were extended.

| # | Feature | Where |
|---|---|---|
| 1 | **Whole-order or part-by-part updates** of one stage (start / complete / hold / resume), with a dry run, per-part savepoints and an updated / skipped / failed report | `POST /orders/{id}/stages/{process}/update`, Flutter `OrderStageScreen` |
| 2 | **Order dashboard**: one card per company order with stage progress (Nesting: Completed, Bending: 12/20 ...), expandable to parts; employee workspace (assigned to me / ready for me / my department) | `GET /orders/board`, `GET /workspace/orders`, Flutter `OrderBoardScreen` ("Board" tab) |
| 3 | **Order-based XP**: one milestone per (order, stage), shared by real contribution, never multiplied by part count, paid once | `services/order_xp.py`, guide 68 |
| 4 | **Automatic handover** to the next required stage with previous-stage context, plus a readable order history | `services/handover.py`, `GET /orders/{id}/timeline`, guide 69 |
| 5 | **Excel bending**: empty cell in a bending column = not required; sheet without the column forces an explicit choice | guide 66 |
| 6 | **QR cutout labels**: one label per part per order (85.6 x 54 mm), A4 grid PDF, unguessable codes, scan screen, **inspections** | guide 65 |
| 7 | **Drawing Vault folders**: validated registration, order link, verify, availability per order, approved-directory policy | guide 67 |
| 8 | **Notification consolidation**: grouped, idempotent, urgent issues stay individual | below |
| 9 | `preferences_screen.dart` replaced with the supplied implementation (unchanged, no compatibility edits were needed) | `lib/features/team/` |

## Default update mode per process
`processes.config.update_mode` = `whole_order` (Nesting, Laser Cutting, Dispatching/Transportation) or `individual` (Bending, Buffing, Packaging,
everything else). Migration 0016 fills it only where the owner has not set it. **Both modes work for every process**; the default only decides which
is shown first. Change it with `PATCH /processes/{id}` `{"config": {"update_mode": "whole_order"}}`.

## What a whole-order update does (and refuses to do)
* touches only parts that really have the stage (enabled, not cancelled, requirement *required*); others are reported as skipped, never counted as work
* never overwrites completed parts; skips parts on hold, blocked, in rework, or whose previous stage is unfinished
* each part is changed inside its own savepoint: fully updated or untouched; `atomic: true` saves nothing if any part fails
* every part keeps its own immutable `production_logs` row (who, when, how many); the order gets ONE `order_events` row, ONE grouped notification and ONE handover
* `client_op_id` makes the call idempotent (a replayed request returns the first result)
* an employee eligible for the process (job title / default task / department) who holds `production.update_own` may start or complete **unassigned**
  parts (they are claimed for him); parts assigned to somebody else are skipped unless he holds `production.update_any`

## Workload counting changed (intended)
For **whole-order** processes the "maximum active tasks" limit counts **order stages** (one order's nesting = 1), not parts, and automatic assignment gives
all parts of such a stage to one employee. Individual-mode processes keep counting every part exactly as before.

## Notifications
* `notify_grouped`: one notification per (user, group) updated in place while unread (`stage_progress` "15/20 eligible parts completed", then replaced by the
  completion notice); a read notification is never rewritten silently
* `(user_id, event_key)` is unique: a replayed event cannot notify twice
* completion notice keeps kind `task_completed` (supervisors with `tasks.assign`); handover notice kind `order_handover`
* **never grouped:** rework, rejected pieces, inspection failures, "no employee available" (`rework_issue`, `reject_issue`, `inspection_failed`, `handover_unstaffed`)
