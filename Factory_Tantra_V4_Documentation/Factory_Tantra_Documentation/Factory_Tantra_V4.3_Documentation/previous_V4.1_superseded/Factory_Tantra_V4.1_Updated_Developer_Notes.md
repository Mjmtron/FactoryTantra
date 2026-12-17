# Developer Notes: V4.1

For the next developer. Read with [Project Structure](Project_Structure.md) and [Testing Guide](Testing_Guide.md).

## 1. Principles that shaped V4.1 (do not break them)
1. **Work must be completable by anyone eligible; XP follows the work recorded.** There is no assignee lock. Never add a "leave task" or "remove participant" operation: history and XP depend on participation being permanent.
2. **Nothing is assumed.** Missing money figures are "not entered", never zero. Variance is computed only where both estimate and actual exist. Unknown drawing matches are never linked automatically (only exact, unique matches, on request).
3. **Append-only history.** Production logs (a database trigger forbids deleting them), audit logs, inventory transactions, cost entries (void, never delete), XP ledger. Corrections add rows; they do not rewrite.
4. **Permissions are enforced on the server for every route.** `tests/test_v41_permissions.py` walks all routes and probes each role; it fails if a route is added without authentication or without the right permission code.
5. **Additive migrations only** (0018, 0019, 0020). Each has a tested downgrade that drops only what it added.

## 2. What was added, and where
| Area | Backend | Desktop |
|---|---|---|
| Shared work | `app/services/task_sharing.py`, `TaskParticipant` model (migration 0018), `app/api/production.py` (`/tasks/{id}/join`, `/share`, `/participants`, `/colleagues`, `/tasks/department`), gate in `services/production._authorise_update`, `services/assignment.claim_task` (claim == join if someone leads) | `pages/MyWork.tsx` (join/take, Team & history dialog, pending XP) |
| XP | `services/order_xp.py`: `_weight` (min 1), `release_deferred`, `pending_for_user`, `settle_cancelled`; `XpDeferred` (0019); `cap_mode` setting; hook in `api/orders.patch_order` | pending XP line in MyWork |
| Departments | `services/departments.py`, routes in `api/users.py`, `Department.description` (0020) | `pages/Departments.tsx` |
| Permissions | `tests/test_v41_permissions.py`; role-permission audit detail in `api/users.set_role_permissions` | `pages/Roles.tsx`, nav entry |
| Audit | `GET /audit/search`, `/audit/categories` in `api/employees.py` | `Audit` in `pages/Lists.tsx` |
| Finance | `COST_KINDS` + variance in `services/owner_analytics.order_profit` | `pages/Profitability.tsx` |
| Inventory/sheets | `POST /inventory/{id}/adjust`, `used_quantity` in `services/sheets` | `pages/Inventory.tsx`, `pages/Sheets.tsx` |
| Notifications | `/notifications/{id}/unread`, `/notifications/bulk`, filters | `pages/Notifications.tsx` |
| Machines | `PATCH /machines/{id}` | `pages/Machines.tsx` |
| Quality | (existing endpoints) | `pages/Quality.tsx` (actionable) |
| Drawing Vault | `core/config.ENV_FILE`, `drawing_library.config_report`, `services/drawings` (revision regex, `can_view_component_drawing`, richer `accessibility`), re-register in `api/drawings.add_folder` | `pages/DrawingVault.tsx` |
| Labels | no server change (the desktop sent an invalid `duplicate_policy`) | `QrLabels` in `pages/Lists.tsx` |
| Dev proxy | | `vite.config.ts` now forwards `/rework`, `/corrections` |
| Android | none | `lib/features/worker/team_sheet.dart`, `available_tasks_screen.dart`, `task_card.dart`, `core/v21/v21_api.dart` |

## 3. Things that will bite you
* **FastAPI >= 0.16x wraps included routers in lazy `_IncludedRouter` objects.** `app.routes` no longer lists routes directly. Use `route.effective_route_contexts()` (see `tests/test_v41_permissions._flat_routes`). `scripts/gen_docs.py` iterates the router modules and still works.
* **`.env` is loaded by absolute path** (`app/core/config.ENV_FILE`). Settings are cached (`lru_cache`): a restart is needed after editing `.env`. Tests change settings with `monkeypatch.setattr(get_settings(), ...)`: **do not** monkeypatch module functions such as `services.drawings.allowed_roots`; other modules import them by name and the patch leaks between tests.
* **React hooks must stay above early returns.** The Drawing Vault crashed once ("rendered more hooks") because a `useState` was added after `if (loading) return`.
* **`Field` passes its label to a single child.** Do not wrap an `<Input>` and a `<datalist>` in a fragment inside `Field` (the label then points at nothing); put the `<datalist>` beside it.
* **The desktop's "Update progress" button** must be shown for `in_progress` **and** `partially_completed`, otherwise nobody can log more after the first partial update.
* **Statuses:** `ComponentProcess.status` becomes `partially_completed` after the first partial update; `completed` is set when the pieces are all done (by the update that logs the last pieces). `mark_completed` on a finished task is a no-op by design.
* **Audit log in tests:** the login fixtures write audit rows; tests that count audit rows must clear the table first (test database only).
* **`xp.configure`, `system.configure`, `finance.*`, `audit.read` are owner-only by default**: tests that change XP settings must use the owner token.
* **Production logs cannot be deleted** (trigger). Test cleanups must work around it, never try to delete them.
* **Starting servers in a sandbox/CI:** do `pkill -f "[u]vicorn app.main"` in its own command; a pattern that also occurs in your own command line kills your shell.

## 4. How to add a feature safely
1. Write the migration (additive, with downgrade) and register the model.
2. Add the route with `require("some.permission")` (add the code to `core/permissions.py` and to the right default roles). Run `tests/test_v41_permissions.py`.
3. If it changes money or XP, write the test first and check it also holds for "missing data".
4. Regenerate the references: `python tools/gen_reference.py <dir>` and `python -m scripts.gen_docs <dir>` (they are produced from the code and must not be edited by hand).
5. Add or extend a browser test for any new desktop screen (Playwright, see Testing Guide).

## 5. Known limits you inherit
See [Known Limitations](../08_Reports/Known_Limitations.md). The most important: nothing was run on Windows or on a phone by the author.


## V4.1 Updated: code map
* **Order drawings:** `app/services/order_drawings.py` (name cleaning, `classify`, `manifest`, `attach_folder`, `auto_link_order`). Hooks: `services/drawings.py::scan_folder` (auto-link after a scan), `services/excel_sync.py` (`pdf_name`, auto-link after approve and bulk apply), `api/orders.py` (create with `drawing_folder`, component create/patch, duplicate). Table `order_drawing_folders` (order, folder, sub-path). `suggestions(..., scope="order"|"all")`.
* **Task department access:** `app/services/task_departments.py`, table `task_department_access` (partial unique index on active rows). Eligibility: `assignment.can_user_work_step` replaces `can_user_work` wherever a step is known; `production.in_scope` also allows added departments.
* **Stock valuation:** columns `inventory_items.unit_price*`; routes `/inventory/valuation`, `/inventory/{id}/price`, `/inventory/prices` in `api/inventory.py`; `finance.read` / `finance.write` only.
* **Desktop:** `pages/OrderDrawings.tsx`, `components/FolderPicker.tsx`, `pages/TaskAccess.tsx`, `pages/StockValue.tsx` (route `/stock-value`).
* **Tests:** `tests/test_v42_*.py`. Migration head assertions are in four older tests (now 0023).
* **Dev proxy:** the new API paths already fall under prefixes in `vite.config.ts`.
