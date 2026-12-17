# V4.1 Updated: Implementation Report

Version string unchanged (4.1.0). Migration head **0023** (0021 drawings, 0022 task departments, 0023 stock unit price): all additive, downgrade tested.

| Item | Result |
|---|---|
| Excel "PDF Name" column, import, export, template, bulk editor | done, tested |
| Order drawing folder, auto-link of exact names, manifest, probable/choose/missing/unlisted | done, tested, browser-checked |
| Per-task department access | done, tested, browser-checked |
| Stock valuation (owner/finance only) | done, tested, browser-checked |
| Android: pending order XP card, notification multi-select | written; syntax-parsed only (not compiled) |
| Windows installation | scripts reviewed, database upgrade rehearsed; installer not run on Windows |
| In-app Help Centre topics for the new features | **not written** (these guides are the documentation) |

## Behaviour change
Before: an exact unique drawing match always waited for an administrator's click. Now it is linked automatically, **only inside the order's own folder**. Orders without a folder behave as before.

## Files
Server: `services/order_drawings.py`, `services/task_departments.py`, `api/drawings.py` (manifest endpoints), `api/inventory.py` (valuation), `api/production.py` (task departments), `services/excel_sync.py`, `services/importer.py`, `services/assignment.py`, `services/task_sharing.py`, `services/production.py`, migrations 0021-0023. Desktop: `pages/OrderDrawings.tsx`, `pages/TaskAccess.tsx`, `pages/StockValue.tsx`, `components/FolderPicker.tsx`, `pages/Orders.tsx`, `pages/Lists.tsx`. Android: `features/awi/pending_order_xp_card.dart`, `features/alerts/notifications_screen.dart`, `features/awi/xp_history_screen.dart`.
