# Factory Tantra V4.3 - change log, API changes and test report

Base: the V4.1 package you uploaded (database head 0023). V4.3 is an update, not a rebuild. Server version **4.3.0**, desktop **4.3.0**, Android **4.3.0+43**. Database head **0026** (three additive migrations).

## 1. Status of the 20 items
Legend: **Done+tested** = implemented and covered by server tests that pass. **Built, unverified** = code written and syntax/type-checked but never run (Android) or not run on Windows. **Partial** / **Not done** are explained.

| # | Item | Status | Notes |
|---|---|---|---|
| 1 | Priority sorting, lowest default | **Done+tested** (server, desktop), **Built, unverified** (Android) | The system has **4** priority levels (1 Urgent, 2 High, 3 Normal, 4 Low), not 3. New orders/sub-orders/parts/imports default to 4. `/tasks/mine` sorts by priority first, deadline only breaks ties. Existing records keep their priority. |
| 2 | Team directory | **Done+tested** (API), **Built, unverified** (Android) | `GET /team/directory`. No profile pictures exist in the system: initials are shown. Desktop has no directory page. |
| 3 | Admin + Employee, one account | **Done+tested** | Admin accounts already produced work; proven by test. Owner/Developer can now be switched on by the **owner** (`PUT /users/{id}/floor-work`). Backend-enforced. |
| 4 | Employee workspace redesign | **Built, unverified** | Four tabs: My Work, Upcoming, Team, Me (replaces Home/Work/Available/Update/Board/Team). Android never compiled. |
| 5 | Search inside an order | **Done+tested** (API), **Built, unverified** (Android) | `GET /orders/{id}/overview?q=`; partial, case-insensitive, scoped to that order. Desktop order page has no search box yet. |
| 6 | Upcoming-order claiming | **Done+tested** (API), **Built, unverified** (Android) | Order-level, per stage; migration 0025. Desktop screen not built. |
| 7 | Board-only order control | **Done+tested** (server), **Built, unverified** (Android) | Server already refused all order edits for employees; locked in by a sweep test. Android: the separate Orders tab was removed; "Create or change orders" is now a button inside the Board (orders.write only). |
| 8 | One-minute Undo | **Done+tested** (server), **Built, unverified** (Android) | Own entry, within 60 s, still the latest entry; refuses when stock was used, stage XP paid, or the next stage started. Desktop has no Undo button. |
| 9 | Developer role access | **Done+tested** | Operational permissions like the Owner; owner-only: `finance.read`, `finance.write`, `users.delete`; only the owner assigns owner/admin/developer roles or grants those permissions. Upgrade is applied once to an untouched developer role. |
| 10 | Desktop employee management | **Done** (type-checked, 15 desktop unit tests pass), backend tested | Employee editor (profile, department, job title, preferences, history/contribution, role, participation, password). Not exercised in a browser. |
| 11 | Departments / job titles / owner has department | **Done+tested** (backend), desktop page type-checked | New Job Titles page; deletion checks (primary + additional titles); department delete asks where people go; owner may have a department/title and appears in the team list. |
| 12 | Inventory vs Sheet separation | **Partial** | `/inventory` and `/inventory/shortages` now list **general stock only** (`?include_sheets=true` for old clients). Both read the same ledger, so totals cannot disagree. **Not done:** write routes of `/inventory` still accept sheet items, kept for backward compatibility with installed apps (blocking them broke 25 existing tests and old phones). Sheet writes should go through `/sheet-inventory`. |
| 13 | Desktop / mobile parity | **Done (audit), Partial (gaps)** | Real comparison in `Feature_Parity_Matrix_V4.3.md`. Gaps: desktop has no team directory, order claiming, undo or in-order search. |
| 14 | Employee mobile UX | **Built, unverified** | Same as 4. Not tried on a phone. |
| 15 | Bottleneck data integrity | **Done+tested** | Root cause fixed in backend queries (see 2). |
| 16 | Automatic desktop startup | **Built, unverified** | `desktop_launcher.ps1`, `install_desktop_launcher.ps1`; backend autostart already existed. Needs a signed-in user for the window (documented, incl. Autologon trade-off). Not run on Windows. |
| 17 | PowerShell guide | **Done** (commands verified against the scripts; scripts syntax-checked) | `Windows_Server_Guide.md`. Not executed on Windows. New `update.ps1`. |
| 18 | Security red team | **Done (see limits)** | `Security_Assessment_and_Remediation_V4.3.md`: 12 findings, 11 fixed, 31 regression tests. No dynamic scan; Android not run. |
| 19 | Database / compatibility | **Done+tested** | Migrations 0024-0026 additive; round trip `0023->0026->0023->0026` on a scratch database with data kept every row. Old apps keep working (no endpoint removed; `/inventory` writes unchanged). |
| 20 | Final testing | **Partial** | 613 backend tests pass; desktop 15 unit tests pass and type-check clean; **Android not compiled or run**, **no Windows execution**, no browser end-to-end run of the new desktop screens. |

## 2. Root cause of the bottleneck bug (item 15)
`reports.bottlenecks` (the desktop Production Bottleneck report) counted every unfinished step whose *part* was not cancelled, without checking the *order's* status. Cancelled and removed (archived) orders therefore still counted. `owner_analytics.process_rates` also counted throughput logged on removed orders. Fix (backend, no frontend filter): one shared definition `OPERATIONAL_ORDER_STATUSES = (open, in_progress)` in `services/performance.py`, used by both; `effective_rows(..., exclude_removed_orders=True)` for capacity. Cancelled and completed orders are excluded from the live backlog (reporting them is separate). People's XP and history still include work on archived orders. There is no cache or materialized view: results are computed live, so cancel/remove/restore take effect immediately. Tests: `test_v43_bottleneck_integrity.py` (cancelled, removed-with-history, restore, completed).

## 3. API changes (additive; nothing removed)
| Endpoint | Purpose | Permission |
|---|---|---|
| `POST /tasks/updates/{log_id}/undo` | undo my own update within 60 s | signed in (own entry only) |
| `POST /tasks/{id}/progress` | response now also carries `undo: {log_id, window_seconds, seconds_left, undo_until}` | unchanged |
| `GET /orders/upcoming`, `POST /orders/{id}/claim` | list / reserve an upcoming stage of a whole order | `tasks.claim` |
| `GET /orders/{id}/claims`, `DELETE /order-claims/{id}` | who reserved; release (own claim or `tasks.assign`) | `orders.read`; own/`tasks.assign` |
| `GET /orders/{id}/overview?q=&limit=` | search within one order | `orders.read` |
| `GET /team/directory?department_id=&process_id=&q=` | team by department | signed in |
| `PUT /users/{id}/floor-work` | owner lets an Owner/Developer account take part in production | owner only |
| `GET /job-titles/{id}/deletion-check` | what depends on a title | `jobtitles.write` |
| `DELETE /departments/{id}?reassign_to=&detach=` | new 409 `department_has_employees` unless one is given | `employees.write` |
| `GET /inventory`, `/inventory/shortages` | general stock only; `?include_sheets=true` restores the old behaviour | `inventory.read` |
| `GET /auth/me` | adds `works_on_floor`, `participates_in_production` | signed in |
| `POST /users`, `PATCH /users/{id}`, `PUT /roles/{id}/permissions` | role assignment and owner-only permissions enforced (403) | as before + owner rules |
| `/docs`, `/openapi.json` | **off by default** (`ENABLE_API_DOCS=true` to enable) | - |
| `GET /attachments/{id}/download` | type from stored extension, sandbox CSP | `orders.read` |

New `.env` settings: `ENABLE_API_DOCS` (default false); `CORS_ORIGINS` default is now `http://localhost:5173,http://127.0.0.1:5173`; `SECRET_KEY` must be 32+ characters and not a placeholder.
Database: `0024` `employees.works_on_floor`; `0025` table `order_claims`; `0026` trigger making `audit_logs` append-only.

## 4. Behaviour changes you should know about
1. New orders default to priority **4 (Low)**; to be seen first, someone must raise it (admin/owner).
2. The Developer role is now operational (it was technical-only in V4.0). Existing developer roles that the owner never customised are upgraded once at start-up.
3. Only the owner can give or change the owner/admin/developer roles (custom lead roles below the actor's rank still work for admins as in V4.2).
4. The server port is reachable only over Tailscale by default (`-AllowLocalNetwork` to change).
5. Deleting a department with people in it needs an explicit choice.
6. `restore.ps1` asks you to type `RESTORE`.
7. A server with a placeholder `SECRET_KEY` will not start; changing the key signs everyone out once.
8. The audit log can no longer be edited or deleted (except by the retention job, which is off by default).

## 5. Test results (run in this build environment: Ubuntu, Python 3.12, PostgreSQL 16)
| Suite | Result |
|---|---|
| Backend (pytest, 51 files, in 5 chunks) | **613 passed, 1 skipped, 0 failed** (614 collected; the last test added, the developer-upgrade test, was run on its own file after the 5-chunk run; excludes the optional browser e2e suite that needs `npm install`) |
| New V4.3 tests (included above) | **66**: priority 3, bottleneck 4, undo 7, roles 6, claims 5, search 2, team 3, board-only 3, job titles 2, security 31 |
| Desktop unit tests (vitest) | 15 passed |
| Desktop type-check (`tsc --noEmit`) and production build | clean; build 4.3.0 copied into `app/web/desktop` |
| Android | **not compiled, not run**. Dart syntax-parsed with the Dart SDK (`dart format`): no syntax errors in the 14 changed/new files. Run `flutter analyze` and `flutter test` first. |
| PowerShell | all 17 scripts parse with PowerShell 7.4 (0 errors); **not executed** |
| Migrations | upgrade/downgrade/upgrade round trip with data: OK |
| Security tooling | `pip-audit`: no known vulnerabilities; `bandit`: 1 medium (false positive), 8 low (reviewed) |
Flakiness note: `test_qr_in_printed_pdf_decodes_to_the_right_part` failed twice in multi-file runs because it compared against *all* labels in the table; it now filters by its own order.
Tests changed on purpose (behaviour changed by design): developer permissions (2 tests), department delete with employees (1), audit-log set-up in two tests (the trigger forbids raw deletes), version strings (4.3.0), migration head (now read from the code).

## 6. What you still have to do yourself
1. `flutter pub get && flutter analyze && flutter test`, then build and try the four employee tabs, Undo, claiming, search on a phone.
2. On the Windows server: `Windows_Server_Guide.md` section 18.
3. Decide: 3 or 4 priority levels; whether to block sheet writes on `/inventory` after all phones are updated.
4. Open the desktop (Ctrl+F5) and click through Employees > Edit, Job Titles, Notifications > Send, Departments > delete.
