# Factory Tantra Server 3.1.1 - order flow release

## Added
* **Whole-order / selected-parts / single-part stage updates** (`POST /orders/{id}/stages/{process}/update`): transactional, per-part savepoints, dry run, idempotent (`client_op_id`), reports updated / skipped / failed.
* **Order board, overview, workspace, readable order timeline** (`/orders/board`, `/orders/{id}/overview`, `/workspace/orders`, `/orders/{id}/timeline`).
* **Order-based XP** (`services/order_xp.py`): one milestone per (order, stage), logarithmic capped size factor, split by real contribution, paid once; configurable (`/xp/order-config`). `xp_mode` default is now `order`.
* **Automatic handover** with previous-stage context (`services/handover.py`), `order_events` history, grouped and idempotent notifications (`notify_grouped`); urgent issues stay individual.
* **QR cutout labels**: `part_labels` (unguessable tokens), A4 PDF (85.6 x 54 mm, 10 per sheet), duplicate-drawing decision, `TANTRA:L:` scanning with order, part, inspection and history.
* **Inspections** (append-only) with permission `inspection.record` or eligibility for an "Inspection" process.
* **Drawing Vault**: validated folder registration, order link, verify, approved directories (`DRAWING_ALLOWED_ROOTS`), time-limited checks, per-order availability, order-aware matching.
* **Excel**: blank bending cell = not required (also on existing parts); sheets without a bending column need `bending_default` (all / none / manual).

## Changed
* Maximum-active-tasks and workload count **order stages** for whole-order processes (Nesting, Laser Cutting, Dispatching); automatic assignment keeps one owner per such stage.
* Per-step `task_completed` notices are replaced by grouped stage notices (`stage_progress`, then `task_completed` when the stage is done).
* Machine ids are validated (an unknown machine used to cause a database error).
* Piece-count achievement XP is disabled in `order` mode.

## Database - migration 0016 (additive, reversible to 0015). Permissions `inspection.record`, `labels.print` (`grants_v10`).

## Tests
See guide 72. Existing suites that verify per-piece XP pin `legacy_xp`; `tests/test_excel.py` passes `bending_default: manual`.
