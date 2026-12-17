# Factory Tantra V4.3 - Desktop / Mobile feature-parity audit

**How this was made (a real comparison, not an estimate):** every API call string was extracted from the Android source (`lib/**/*.dart`) and from the desktop source (`src/**/*.ts(x)`), normalised (`/orders/{id}`), and compared with the 343 endpoints the backend actually exposes (OpenAPI). An endpoint is *used* by a client when its code calls it.

**Limits you should know:** (1) calls built from variables or helper functions the scan cannot read are missed, so *Neither* is an upper bound; (2) 'used' does not prove the screen works - nothing here was run on a phone or in a browser against the live server; (3) Owner / Admin / Employee / Developer are one app with permission-driven screens, so the 'per role' view is in section 3.

## 1. Totals (endpoints, excluding docs/health)

| Used by both | Mobile only | Desktop only | Used by neither |
|---|---|---|---|
| 80 | 82 | 63 | 117 |

## 2. By feature area

| Area | Both | Mobile only | Desktop only | Neither |
|---|---|---|---|---|
| `/achievements` | 1 | 1 | 0 | 1 |
| `/anomalies` | 1 | 1 | 0 | 0 |
| `/attachments` | 0 | 1 | 0 | 3 |
| `/audit` | 0 | 0 | 2 | 1 |
| `/auth` | 1 | 2 | 0 | 6 |
| `/bulk-edit` | 0 | 2 | 0 | 0 |
| `/companies` | 1 | 1 | 0 | 1 |
| `/components` | 0 | 8 | 0 | 8 |
| `/corrections` | 3 | 1 | 0 | 0 |
| `/dashboard` | 0 | 3 | 0 | 0 |
| `/departments` | 2 | 0 | 5 | 1 |
| `/dev` | 14 | 0 | 2 | 3 |
| `/drawings` | 5 | 4 | 16 | 11 |
| `/employees` | 0 | 1 | 0 | 0 |
| `/excel` | 3 | 0 | 0 | 7 |
| `/help` | 4 | 0 | 0 | 0 |
| `/import` | 0 | 0 | 0 | 4 |
| `/inventory` | 4 | 3 | 5 | 1 |
| `/inventory-categories` | 1 | 0 | 0 | 1 |
| `/job-titles` | 2 | 0 | 3 | 0 |
| `/labels` | 0 | 0 | 0 | 1 |
| `/leaderboard` | 0 | 1 | 0 | 0 |
| `/leaderboards` | 0 | 1 | 0 | 0 |
| `/machines` | 2 | 0 | 4 | 2 |
| `/materials` | 0 | 1 | 0 | 3 |
| `/me` | 0 | 1 | 0 | 0 |
| `/notifications` | 6 | 2 | 2 | 1 |
| `/order-claims` | 0 | 0 | 0 | 1 |
| `/orders` | 3 | 14 | 0 | 4 |
| `/owner` | 0 | 0 | 10 | 6 |
| `/performance` | 0 | 2 | 0 | 0 |
| `/permissions` | 0 | 0 | 1 | 0 |
| `/process-templates` | 0 | 1 | 0 | 2 |
| `/processes` | 1 | 2 | 0 | 2 |
| `/production` | 0 | 1 | 0 | 0 |
| `/reports` | 1 | 0 | 1 | 0 |
| `/rework` | 0 | 0 | 1 | 0 |
| `/roles` | 1 | 0 | 1 | 1 |
| `/scan` | 0 | 1 | 0 | 0 |
| `/settings` | 2 | 2 | 0 | 0 |
| `/sheet-inventory` | 3 | 1 | 1 | 1 |
| `/sheet-sizes` | 0 | 0 | 0 | 3 |
| `/skills` | 0 | 4 | 0 | 4 |
| `/status` | 0 | 0 | 0 | 1 |
| `/storage` | 0 | 0 | 2 | 13 |
| `/suborders` | 0 | 1 | 0 | 1 |
| `/sync` | 0 | 1 | 0 | 1 |
| `/system` | 0 | 1 | 0 | 2 |
| `/tasks` | 11 | 5 | 3 | 9 |
| `/team` | 0 | 1 | 0 | 0 |
| `/training` | 0 | 2 | 0 | 1 |
| `/users` | 6 | 0 | 4 | 6 |
| `/workspace` | 0 | 1 | 0 | 0 |
| `/workspaces` | 0 | 3 | 0 | 2 |
| `/xp` | 2 | 5 | 0 | 2 |

### Mobile-only endpoints (candidates for desktop work)

- **/achievements**: POST /achievements/evaluate
- **/anomalies**: POST /anomalies/{aid}/review
- **/attachments**: GET /attachments
- **/auth**: GET /auth/me; PATCH /auth/me
- **/bulk-edit**: POST /bulk-edit/apply; POST /bulk-edit/preview
- **/companies**: POST /companies
- **/components**: GET /components; GET /components/{cid}; GET /components/{cid}/inspections; GET /components/{cid}/scan; POST /components/{cid}/inspections; POST /components/{cid}/workflow/steps; PUT /components/{cid}/bending; PUT /components/{cid}/workflow/steps/{step_id}/enabled
- **/corrections**: POST /corrections/{cid}/decision
- **/dashboard**: GET /dashboard/intelligence; GET /dashboard/owner; GET /dashboard/progress
- **/drawings**: GET /drawings/components/{cid}/info; GET /drawings/components/{cid}/search; GET /drawings/my-tasks; GET /drawings/{aid}/info
- **/employees**: GET /employees/workload
- **/inventory**: DELETE /inventory/{item_id}; GET /inventory/{item_id}; POST /inventory/{item_id}/transfer
- **/leaderboard**: GET /leaderboard
- **/leaderboards**: GET /leaderboards
- **/materials**: GET /materials
- **/me**: GET /me/stats
- **/notifications**: POST /notifications/clear; POST /notifications/{nid}/read
- **/orders**: DELETE /orders/{oid}; GET /orders/board; GET /orders/upcoming; GET /orders/{oid}/dashboard; GET /orders/{oid}/overview; GET /orders/{oid}/timeline; GET /orders/{oid}/tree; GET /orders/{oid}/xp; PATCH /orders/{oid}; POST /orders/{oid}/duplicate; POST /orders/{oid}/reserve-material; POST /orders/{oid}/restore ...
- **/performance**: GET /performance/me; GET /performance/users/{uid}
- **/process-templates**: GET /process-templates
- **/processes**: POST /processes; PUT /processes/order
- **/production**: GET /production/my-entries
- **/scan**: GET /scan
- **/settings**: GET /settings/require-machine; PUT /settings/require-machine
- **/sheet-inventory**: POST /sheet-inventory/issue
- **/skills**: GET /skills/me; GET /skills/recommendations; GET /skills/users/{uid}; POST /skills/assessments
- **/suborders**: POST /suborders/{sid}/components
- **/sync**: POST /sync/batch
- **/system**: GET /system/health
- **/tasks**: POST /tasks/auto-assign; POST /tasks/bulk-progress; POST /tasks/updates/{log_id}/undo; POST /tasks/{tid}/assign; POST /tasks/{tid}/complete
- **/team**: GET /team/directory
- **/training**: GET /training/users/{uid}; POST /training
- **/workspace**: GET /workspace/orders
- **/workspaces**: GET /workspaces/handover/{cid}; GET /workspaces/mine; GET /workspaces/{key}/jobs
- **/xp**: GET /xp/config; GET /xp/users/{user_id}; POST /xp/adjust; POST /xp/verify/{log_id}; PUT /xp/config

### Desktop-only endpoints

- **/audit**: GET /audit/categories; GET /audit/search
- **/departments**: DELETE /departments/{did}/members/{uid}; GET /departments/{did}; PATCH /departments/{did}; PUT /departments/{did}/members; PUT /departments/{did}/processes
- **/dev**: POST /dev/maintenance/health-check; POST /dev/maintenance/integrity-check
- **/drawings**: DELETE /drawings/aliases/{aid}; DELETE /drawings/folders/{fid}; DELETE /drawings/orders/{oid}/folder; GET /drawings/aliases; GET /drawings/browse; GET /drawings/library/names; GET /drawings/library/status; GET /drawings/library/unmatched; GET /drawings/orders/{oid}/manifest; PATCH /drawings/aliases/{aid}; POST /drawings/aliases; POST /drawings/links ...
- **/inventory**: GET /inventory/shortages; GET /inventory/valuation; PATCH /inventory/{item_id}; POST /inventory/{item_id}/adjust; PUT /inventory/{item_id}/price
- **/job-titles**: DELETE /job-titles/{tid}; GET /job-titles/{tid}/deletion-check; PATCH /job-titles/{tid}
- **/machines**: DELETE /machines/{mid}; GET /machines/{mid}/history; PATCH /machines/{mid}; POST /machines/{mid}/status
- **/notifications**: DELETE /notifications/sent/{message_id}; PATCH /notifications/sent/{message_id}
- **/owner**: GET /owner/bottlenecks; GET /owner/delivery; GET /owner/finance/orders/{oid}; GET /owner/finance/profitability; GET /owner/inventory; GET /owner/overview; GET /owner/utilisation; POST /owner/finance/costs/{cid}/void; POST /owner/finance/orders/{oid}/costs; PUT /owner/finance/orders/{oid}/price
- **/permissions**: GET /permissions
- **/reports**: GET /reports
- **/rework**: GET /rework
- **/roles**: PUT /roles/{rid}/permissions
- **/sheet-inventory**: POST /sheet-inventory/{item_id}/adjust
- **/storage**: GET /storage/backups; GET /storage/dashboard
- **/tasks**: DELETE /tasks/{tid}/departments/{department_id}; GET /tasks/{tid}/departments; PUT /tasks/{tid}/departments
- **/users**: DELETE /users/{uid}; GET /users/{uid}/deletion-check; PATCH /users/{uid}; PUT /users/{uid}/floor-work

### Backend endpoints that neither client calls

- **/achievements**: POST /achievements/award
- **/attachments**: DELETE /attachments/{aid}; GET /attachments/{aid}/download; POST /attachments
- **/audit**: GET /audit
- **/auth**: POST /auth/login; POST /auth/logout; POST /auth/refresh; POST /auth/web/login; POST /auth/web/logout; POST /auth/web/refresh
- **/companies**: PATCH /companies/{cid}
- **/components**: DELETE /components/{cid}; DELETE /components/{cid}/workflow/steps/{step_id}; GET /components/{cid}/qr.png; GET /components/{cid}/workflow/history; PATCH /components/{cid}; POST /components/{cid}/workflow/steps/{step_id}/override; PUT /components/{cid}/workflow/order; PUT /components/{cid}/workflow/steps/{step_id}/requirement
- **/departments**: DELETE /departments/{did}
- **/dev**: POST /dev/maintenance/backup; POST /dev/maintenance/restart-service; POST /dev/maintenance/verify-backup
- **/drawings**: DELETE /drawings/links/{lid}; GET /drawings; GET /drawings/components/{cid}; GET /drawings/components/{cid}/file; GET /drawings/components/{cid}/page/{n}.png; GET /drawings/components/{cid}/suggestions; GET /drawings/folders/policy; GET /drawings/orders/{oid}/suggestions; GET /drawings/{aid}/page/{n}.png; GET /drawings/{did}/file ...
- **/excel**: GET /excel/compare; GET /excel/components/{cid}/revisions; GET /excel/sessions/{sid}; GET /excel/sessions/{sid}/file; GET /excel/template; POST /excel/inspect; POST /excel/preview
- **/import**: GET /import/export; GET /import/template; POST /import/orders; POST /import/orders/update
- **/inventory**: PUT /inventory/prices
- **/inventory-categories**: POST /inventory-categories
- **/labels**: POST /labels/{token}/inspections
- **/machines**: POST /machines/{mid}/maintenance; POST /machines/{mid}/report-fault
- **/materials**: PATCH /materials/{mid}; POST /materials; PUT /materials/{mid}/thicknesses
- **/notifications**: POST /notifications/{nid}/unread
- **/order-claims**: DELETE /order-claims/{claim_id}
- **/orders**: GET /orders/{oid}/claims; POST /orders/{oid}/claim; POST /orders/{oid}/labels; POST /orders/{oid}/labels/pdf
- **/owner**: GET /owner/capacity; GET /owner/delay-risk; GET /owner/export/{kind}.csv; GET /owner/finance/revenue-expenses; GET /owner/quality; GET /owner/security/login-failures
- **/process-templates**: PATCH /process-templates/{tid}; POST /process-templates
- **/processes**: DELETE /processes/{pid}; PATCH /processes/{pid}
- **/roles**: POST /roles
- **/sheet-inventory**: POST /sheet-inventory/return
- **/sheet-sizes**: GET /sheet-sizes; PATCH /sheet-sizes/{sid}; POST /sheet-sizes
- **/skills**: GET /skills/assessments/{uid}; GET /skills/overrides; GET /skills/requirements; PUT /skills/requirements/{process_id}
- **/status**: GET /status
- **/storage**: GET /storage/archive-candidates; GET /storage/config; GET /storage/db-health; GET /storage/duplicates; GET /storage/runs; POST /storage/backups/mirror; POST /storage/backups/restore-test; POST /storage/backups/verify; POST /storage/cleanup; POST /storage/db-maintain ...
- **/suborders**: PATCH /suborders/{sid}
- **/sync**: GET /sync/notifications
- **/system**: GET /system/retention; POST /system/retention/run
- **/tasks**: GET /tasks/department; GET /tasks/{tid}/contributions; GET /tasks/{tid}/history; PATCH /tasks/{tid}/schedule; POST /tasks/{tid}/block; POST /tasks/{tid}/cancel; POST /tasks/{tid}/hold; POST /tasks/{tid}/join; PUT /tasks/{tid}/contributions
- **/training**: POST /training/{tid}/complete
- **/users**: GET /users/{uid}/xp-awards; POST /users/{uid}/archive; POST /users/{uid}/award-xp; POST /users/{uid}/deactivate; POST /users/{uid}/reactivate; POST /users/{uid}/unarchive
- **/workspaces**: PUT /workspaces/processes/{pid}; PUT /workspaces/users/{uid}/titles
- **/xp**: GET /xp/order-config; PUT /xp/order-config

## 3. The desktop requirements from the brief (item 13), checked one by one
Status words: **Done** = screen exists, calls the backend, permission-controlled, backed by server tests. **New in V4.3** = added in this release. **Gap** = not available on that client.

| Requirement | Desktop status | Where / evidence |
|---|---|---|
| Employee profile editing | **New in V4.3 - Done** | Employees > Edit (profile, department, job title, availability); `PATCH /users/{id}`; server tests `test_v4_employees`, `test_v43_roles` |
| Department management | Done (extended in V4.3) | Departments page; deletion now asks where people go (`department_has_employees`); `test_v43_job_titles` |
| Job-title management | **New in V4.3 - Done** | Job Titles page; deletion-check endpoint; `test_v43_job_titles` |
| Change role / permissions | Done; role changes owner-only | Employees > Edit > Access; Roles & Permissions page; `test_v43_roles` |
| Activate / deactivate employee | Done | Employees page (archive/deactivate, never destroys history) |
| Employee task history & contribution | **New in V4.3 - Done** | Employees > Edit > History & contribution (`GET /users/{id}/profile`) |
| Employee task preferences | **New in V4.3 - Done** | Employees > Edit > Work preferences (`PUT /users/{id}/preferences`) |
| Inventory management | Done; lists general stock only | Inventory page; sheets are excluded from `/inventory` listings |
| Sheet management | Done | Sheets page (`/sheet-inventory`) |
| Complete order Board | Done (Orders page) | order creation/changes only here (server-enforced, `test_v43_board_only`) |
| Production monitoring | Done | Production Workflow page; Dashboard |
| Task management | Done | Workflow / Task Access pages |
| Notifications and deletion | Done; **sending added in V4.3** | Notifications page: delete one/all; Send / edit / unsend messages |
| Audit-log searching | Done (partial, case-insensitive, owner-only) | Audit Logs page; `test_v41_audit_labels` |
| Profitability (owner-only) | Done | Profitability page; server returns 403 to everyone else (`test_v43_security`) |
| Production bottleneck analysis | Done; **data-integrity bug fixed in V4.3** | Dashboard / Reports; `test_v43_bottleneck_integrity` |
| System monitoring | Done | Developer Console, Storage Management |
| Reconnect after server restart | **New in V4.3** | Red "server not reachable" bar, auto-reload; not yet seen on a real outage |

## 4. Features that exist on mobile (V4.3) but NOT on the desktop - the honest gaps
| Feature | Mobile | Desktop | Note |
|---|---|---|---|
| Team directory | Yes (Team tab) | **No** | `GET /team/directory` is ready; a desktop page would be small |
| Claim an upcoming ORDER | Yes (Upcoming tab) | **No** | `GET /orders/upcoming`, `POST /orders/{id}/claim`; desktop can only *see* claims via `GET /orders/{id}/claims` (not wired to a screen) |
| One-minute Undo of a task update | Yes (snackbar) | **No** | `POST /tasks/updates/{log_id}/undo`; desktop My Work does not show it yet |
| Search inside an order | Yes (order screen) | **No** | `GET /orders/{id}/overview?q=`; the desktop order page does not have the search box yet |
| Admin + Employee in one account (My Work tab for admins) | Yes | Partly (My Work shows for employee mode only) | |
| Owner/Developer "takes part in production" switch | n/a | Yes (Employees > Edit > Access) | owner only |

## 5. Implemented but not proven to work
Nothing in the Android app was compiled or run (no Flutter SDK in the build environment; Dart files were only syntax-parsed). Desktop code type-checks and its 15 unit tests pass, but no browser session against the live server was run in this build. Treat every screen listed as "Done" on the clients as *built and wired*, and use the test list in `Windows_Server_Guide.md` section 18 plus a phone walk-through to prove it.
