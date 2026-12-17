# API Reference

> Generated from the V4.1.0 source code by `tools/gen_reference.py`. Do not edit by hand: change the code and regenerate.

335 operations in 30 groups. Interactive documentation is served by the running server at `/docs` (OpenAPI at `/openapi.json`). Every endpoint except `/status`, `/health`, `/auth/login`, `/auth/refresh`, `/auth/web/*` needs `Authorization: Bearer <token>`; the permission each one needs is enforced on the server (see Permissions_Matrix).

## auth

| Method | Path | Summary |
|---|---|---|
| POST | `/auth/change-password` | Change Password |
| POST | `/auth/login` | Login |
| POST | `/auth/logout` | Logout |
| GET | `/auth/me` | Me |
| PATCH | `/auth/me` | Anyone may edit their own name, username and phone. (Role changes need an administrator; the password has its own endpoint.) |
| POST | `/auth/refresh` | Refresh |
| POST | `/auth/web/login` | Browser sign-in for the desktop application (all roles; what each sees is decided by its permissions). The refresh token lives in an HttpOnly, SameSite=Strict cookie |
| POST | `/auth/web/logout` | Web Logout |
| POST | `/auth/web/refresh` | Web Refresh |

## awi

| Method | Path | Summary |
|---|---|---|
| GET | `/anomalies` | List Anomalies |
| POST | `/anomalies/{aid}/review` | Review Anomaly |
| GET | `/corrections` | List Corrections |
| POST | `/corrections` | Request Correction |
| GET | `/corrections/error-classes` | Error Classes |
| POST | `/corrections/{cid}/decision` | Decide Correction |
| GET | `/production/my-entries` | My Entries |
| POST | `/xp/adjust` | Adjust Xp |
| GET | `/xp/config` | Get Xp Config |
| PUT | `/xp/config` | Put Xp Config |
| GET | `/xp/me` | My Xp |
| GET | `/xp/users/{user_id}` | User Xp |
| POST | `/xp/verify/{log_id}` | Verify Xp |

## bulk-edit

| Method | Path | Summary |
|---|---|---|
| POST | `/bulk-edit/apply` | All-or-nothing. Every rule of the Excel sync applies (completed production is never reset, specification changes |
| POST | `/bulk-edit/preview` | Show exactly which components a shared edit would change (and what needs a decision) - writes nothing. |

## catalog

| Method | Path | Summary |
|---|---|---|
| GET | `/inventory-categories` | List Categories |
| POST | `/inventory-categories` | Create Category |
| GET | `/machines` | List Machines |
| POST | `/machines` | Create Machine |
| DELETE | `/machines/{mid}` | Remove a machine. Erased when nothing refers to it, otherwise retired (hidden) because production history names it. |
| PATCH | `/machines/{mid}` | v4.1: rename a machine / change its category or department. Status changes keep their own audited endpoint. |
| GET | `/machines/{mid}/history` | Machine History |
| POST | `/machines/{mid}/maintenance` | Add Maintenance |
| POST | `/machines/{mid}/report-fault` | Report Fault |
| POST | `/machines/{mid}/status` | Set Machine Status |
| GET | `/materials` | List Materials |
| POST | `/materials` | Create Material |
| PATCH | `/materials/{mid}` | Patch Material |
| PUT | `/materials/{mid}/thicknesses` | Replace the configured thickness list of a material+grade. Values must lie inside its specification range. |
| GET | `/processes` | List Processes |
| POST | `/processes` | Create Process |
| PUT | `/processes/order` | Reorder Processes |
| DELETE | `/processes/{pid}` | Delete Process |
| PATCH | `/processes/{pid}` | Patch Process |

## dashboard

| Method | Path | Summary |
|---|---|---|
| GET | `/dashboard/owner` | Owner Dashboard |
| GET | `/dashboard/progress` | by = order / company / suborder / component / employee / department / stage |
| GET | `/leaderboard` | Leaderboard |
| GET | `/me/stats` | My Stats |

## developer

| Method | Path | Summary |
|---|---|---|
| POST | `/dev/api-probe` | GET-only probe of a registered route, executed as the calling developer (same token, same permissions). |
| GET | `/dev/database` | Database |
| GET | `/dev/database/integrity` | Database Integrity |
| GET | `/dev/diagnostics` | Diagnostics |
| GET | `/dev/errors` | Errors |
| GET | `/dev/errors/{eid}` | Error Detail |
| GET | `/dev/health` | Health |
| POST | `/dev/maintenance/backup` | Trigger Backup |
| GET | `/dev/maintenance/backups` | Backup History |
| GET | `/dev/maintenance/drawing-scanner` | Drawing Scanner |
| POST | `/dev/maintenance/health-check` | Run Health |
| POST | `/dev/maintenance/integrity-check` | Run Integrity |
| GET | `/dev/maintenance/logs` | Service Logs |
| POST | `/dev/maintenance/restart-service` | Ends the backend process cleanly after the response is sent. The Windows service / scheduled task configured by |
| GET | `/dev/maintenance/updates` | No online update feed exists (the system is self-hosted and cloud-free): updates are applied manually from a release package. |
| POST | `/dev/maintenance/verify-backup` | Deep verification of one named backup (restore readiness check). Does not change anything. |
| GET | `/dev/network` | Network |
| GET | `/dev/routes` | List Routes |
| GET | `/dev/versions` | Versions |

## drawings

| Method | Path | Summary |
|---|---|---|
| GET | `/drawings` | Search |
| GET | `/drawings/aliases` | List Aliases |
| POST | `/drawings/aliases` | Add Alias |
| DELETE | `/drawings/aliases/{aid}` | Removing an alias only changes future matching. Existing approved links are never touched. |
| PATCH | `/drawings/aliases/{aid}` | Edit Alias |
| GET | `/drawings/browse` | Server-side folder picker. Lists sub-folders only, and only inside DRAWING_ALLOWED_ROOTS. |
| GET | `/drawings/components/{cid}` | Component Drawing |
| GET | `/drawings/components/{cid}/file` | Component Drawing File |
| GET | `/drawings/components/{cid}/info` | Vault Info |
| GET | `/drawings/components/{cid}/page/{n}.png` | Vault Page |
| GET | `/drawings/components/{cid}/search` | Pages of the drawing that contain the text (vector PDFs only; scanned drawings have no text layer). |
| GET | `/drawings/components/{cid}/suggestions` | scope=order (default): only the order's drawing folder(s) when it has any; scope=all: every registered folder. |
| GET | `/drawings/folders` | Folders |
| POST | `/drawings/folders` | Add Folder |
| GET | `/drawings/folders/policy` | Folder Policy |
| DELETE | `/drawings/folders/{fid}` | Deactivate Folder |
| PATCH | `/drawings/folders/{fid}` | Edit Folder |
| POST | `/drawings/folders/{fid}/verify` | Verify Folder |
| GET | `/drawings/library/names` | Folder names found in the registered library folders, with file counts and whether an alias or a known identity covers them - |
| GET | `/drawings/library/status` | Library Status |
| GET | `/drawings/library/unmatched` | Indexed drawings that are not linked to any component yet (the 'unmatched drawing' warning list). |
| POST | `/drawings/links` | Link |
| DELETE | `/drawings/links/{lid}` | Unlink |
| GET | `/drawings/my-tasks` | My open steps (led OR joined - shared work) with the drawing state of each part (for the Worker Mode task list). |
| GET | `/drawings/orders/{oid}/availability` | Drawing availability of every part of an order. Workers get states and plain messages only (never server paths or |
| DELETE | `/drawings/orders/{oid}/folder` | Stop using a folder for this order. Drawings already linked to parts stay linked; nothing is deleted. |
| PUT | `/drawings/orders/{oid}/folder` | Choose the folder (inside the approved root) that holds this order's PDFs - at any time, before or after production starts. |
| POST | `/drawings/orders/{oid}/link-unique` | Admin-triggered: links only components with exactly one exact match (identical copies count as one). |
| GET | `/drawings/orders/{oid}/manifest` | The order's drawing list (from the Excel 'pdf name' column) against the PDFs in its drawing folder(s): which parts are linked, |
| POST | `/drawings/orders/{oid}/match` | Re-scan the order's folders, link every part with an exact name match (and, when asked, the single probable ones), report the rest. |
| GET | `/drawings/orders/{oid}/suggestions` | Per component: linked / unique match / several matches (admin must choose) / no drawing found. |
| POST | `/drawings/scan` | Scan |
| GET | `/drawings/{did}/file` | Drawing File |
| PATCH | `/drawings/{did}/metadata` | Confirm Meta |

## employees

| Method | Path | Summary |
|---|---|---|
| GET | `/audit` | Audit Log |
| GET | `/audit/categories` | Action categories = the text before the first dot (drawings.scan -> drawings; 'login' stays 'login'). |
| GET | `/audit/search` | v4.1 partial, case-insensitive audit search + filters + pagination. Read-only: audit rows are never changed. |
| GET | `/tasks/{tid}/history` | Every assignment / claim / reassignment / reschedule / cancel recorded for one task. |
| PUT | `/users/{uid}/availability` | Put Availability |
| GET | `/users/{uid}/preferences` | Get Preferences |
| PUT | `/users/{uid}/preferences` | Put Preferences |

## excel-sync

| Method | Path | Summary |
|---|---|---|
| GET | `/excel/compare` | Compare |
| GET | `/excel/components/{cid}/revisions` | Old specifications of one component (before each Excel / bulk change). |
| POST | `/excel/inspect` | Read the header row and suggest the column mapping, so customers with different Excel layouts can still import. |
| POST | `/excel/preview` | Compare the file with the database WITHOUT changing any order. Returns every detected change for review. |
| GET | `/excel/sessions` | Excel revision history (newest first), with who uploaded, when, and what was detected/applied/rejected. |
| GET | `/excel/sessions/{sid}` | Get Session |
| POST | `/excel/sessions/{sid}/approve` | Apply the previewed changes in ONE transaction (all or nothing). Rows needing a decision must have one. |
| GET | `/excel/sessions/{sid}/file` | Download Original |
| POST | `/excel/sessions/{sid}/reject` | Reject |
| GET | `/excel/template` | Template |

## files

| Method | Path | Summary |
|---|---|---|
| GET | `/attachments` | List Attachments |
| POST | `/attachments` | Upload |
| DELETE | `/attachments/{aid}` | Delete |
| GET | `/attachments/{aid}/download` | Download |

## help

| Method | Path | Summary |
|---|---|---|
| GET | `/help/guides` | Searchable list. q matches feature names, roles, tags, common problems, error messages and step text. |
| GET | `/help/guides/{gid}` | Guide |
| GET | `/help/tutorials` | Tutorials |
| GET | `/help/tutorials/{tid}` | Tutorial |

## import

| Method | Path | Summary |
|---|---|---|
| GET | `/import/export` | Download current orders/components as Excel (with component_id) - edit it, then upload to /import/orders/update. |
| POST | `/import/orders` | Import Orders |
| POST | `/import/orders/update` | Bulk UPDATE of existing orders/components (and adding components) from Excel/CSV. All-or-nothing; blank cells mean 'unchanged'. |
| GET | `/import/template` | Template |

## insights

| Method | Path | Summary |
|---|---|---|
| GET | `/components/{cid}/qr.png` | PNG QR for the component sticker/drawing. The code is the immutable internal Component ID, so a label printed |
| GET | `/components/{cid}/scan` | Component Scan |
| GET | `/drawings/{aid}/info` | Drawing Info |
| GET | `/drawings/{aid}/page/{n}.png` | One page as PNG (1-based). `rotate` 0/90/180/270, `scale` zoom (thumbnails: thumb=true). The app pinches/zooms the image. |
| GET | `/orders/{oid}/dashboard` | Order Dashboard |
| GET | `/orders/{oid}/tree` | ORDER -> PRODUCTS (sub-orders) -> SUB-PRODUCTS (components) -> PROCESSES. Collapsed by default: processes are only |
| GET | `/rework` | Rejected / rework quantities per task with the last reason and the employee responsible (from the production log). |
| GET | `/scan` | Resolve a scanned QR text (TANTRA:C:<id>) to the component with order, drawing, quantity, material, thickness, |
| GET | `/system/health` | System Health |

## inventory

| Method | Path | Summary |
|---|---|---|
| GET | `/inventory` | List Items |
| POST | `/inventory` | Create Item |
| PUT | `/inventory/prices` | Set many prices in ONE transaction: if any item id is unknown nothing is changed. |
| GET | `/inventory/shortages` | Shortages |
| GET | `/inventory/valuation` | Valuation |
| DELETE | `/inventory/{item_id}` | Remove a stock item from the lists. Remaining stock must be confirmed with write_off=true (it is written off through the |
| GET | `/inventory/{item_id}` | Get Item |
| PATCH | `/inventory/{item_id}` | Patch Item |
| POST | `/inventory/{item_id}/adjust` | v4.1: a stock correction (stock count, found/lost) for ANY item. It is a new ledger row (adjust_in / adjust_out) with a reason; |
| GET | `/inventory/{item_id}/history` | History |
| PUT | `/inventory/{item_id}/price` | Set (or clear, with null) the unit price of one item. Audited with old and new value. |
| POST | `/inventory/{item_id}/transactions` | Post Tx |
| POST | `/inventory/{item_id}/transfer` | Transfer |

## job titles

| Method | Path | Summary |
|---|---|---|
| GET | `/job-titles` | List Job Titles |
| POST | `/job-titles` | Create Job Title |
| DELETE | `/job-titles/{tid}` | Delete Job Title |
| PATCH | `/job-titles/{tid}` | Patch Job Title |

## maintenance

| Method | Path | Summary |
|---|---|---|
| GET | `/system/retention` | Clean-up policy, when it last ran, database / storage size and the biggest tables. |
| POST | `/system/retention/run` | Run the clean-up now (dry_run=true only reports what it would remove). |

## notifications

| Method | Path | Summary |
|---|---|---|
| GET | `/notifications` | My notifications. v4.1 filters: kind, read (true/false), q (title/body contains, case-insensitive). |
| POST | `/notifications/bulk` | v4.1: act on several of MY notifications at once. Only my own copies are touched; deleting a notification never touches the |
| POST | `/notifications/clear` | Delete my own notifications (read ones by default, or all of them). Other people's copies are untouched. |
| POST | `/notifications/read-all` | Mark every notification of the caller as read. Answers 200 {"updated": n} (it used to answer an empty 204, which some |
| POST | `/notifications/send` | Send Message |
| GET | `/notifications/sent` | Messages I sent, newest first, with how many people received / read each one. |
| DELETE | `/notifications/sent/{message_id}` | Unsend: remove the message from every recipient's inbox. |
| PATCH | `/notifications/sent/{message_id}` | Edit the title / text of a message I sent; every recipient's copy changes and is marked 'edited'. |
| DELETE | `/notifications/{nid}` | Delete one of MY notifications (only my copy). |
| POST | `/notifications/{nid}/read` | Mark Read |
| POST | `/notifications/{nid}/unread` | Mark Unread |

## orderflow

| Method | Path | Summary |
|---|---|---|
| GET | `/components/{cid}/inspections` | Inspection History |
| POST | `/components/{cid}/inspections` | Record Inspection |
| POST | `/labels/{token}/inspections` | Inspect By Label |
| GET | `/orders/board` | Order Board |
| POST | `/orders/{oid}/labels` | Ensure Labels |
| POST | `/orders/{oid}/labels/pdf` | GENERATE CUTOUT LABELS: one A4-packed PDF, one label per part. Safe to call again: the same QR identities are re-printed. |
| GET | `/orders/{oid}/overview` | Order Overview |
| POST | `/orders/{oid}/stages/{process_id}/update` | Stage Update |
| GET | `/orders/{oid}/timeline` | Order Timeline |
| GET | `/orders/{oid}/xp` | Order Xp Awards |
| GET | `/workspace/orders` | My Workspace |
| GET | `/xp/order-config` | Get Order Xp |
| PUT | `/xp/order-config` | Put Order Xp |
| GET | `/xp/pending` | v4.1: my carried-over XP and an estimate of what I will get on stages I have worked on that are not finished yet. |

## orders

| Method | Path | Summary |
|---|---|---|
| GET | `/companies` | List Companies |
| POST | `/companies` | Create Company |
| PATCH | `/companies/{cid}` | Patch Company |
| GET | `/components` | List Components |
| DELETE | `/components/{cid}` | Delete Component |
| GET | `/components/{cid}` | Get Component |
| PATCH | `/components/{cid}` | Patch Component |
| PUT | `/components/{cid}/bending` | Switch bending on/off for ONE part. Other parts of the order are never touched; completed work and history are kept; |
| GET | `/components/{cid}/workflow/history` | Workflow History |
| PUT | `/components/{cid}/workflow/order` | Reorder Steps |
| POST | `/components/{cid}/workflow/steps` | Add Step |
| DELETE | `/components/{cid}/workflow/steps/{step_id}` | Remove Step |
| PUT | `/components/{cid}/workflow/steps/{step_id}/enabled` | Enable Step |
| POST | `/components/{cid}/workflow/steps/{step_id}/override` | Override Step |
| PUT | `/components/{cid}/workflow/steps/{step_id}/requirement` | Set Requirement |
| GET | `/orders` | List Orders |
| POST | `/orders` | Create Order |
| DELETE | `/orders/{oid}` | Remove a completed, cancelled or wrongly entered order (see services/removal.py for exactly what happens). |
| GET | `/orders/{oid}` | Get Order |
| PATCH | `/orders/{oid}` | Patch Order |
| POST | `/orders/{oid}/duplicate` | Duplicate Order |
| POST | `/orders/{oid}/reserve-material` | Reserve Material |
| POST | `/orders/{oid}/restore` | Restore Order Api |
| POST | `/orders/{oid}/suborders` | Create Suborder |
| PATCH | `/suborders/{sid}` | Patch Suborder |
| POST | `/suborders/{sid}/components` | Create Component |

## owner

| Method | Path | Summary |
|---|---|---|
| GET | `/owner/bottlenecks` | Bottlenecks |
| GET | `/owner/capacity` | Capacity |
| GET | `/owner/delay-risk` | Delay Risk |
| GET | `/owner/delivery` | Delivery |
| GET | `/owner/export/{kind}.csv` | Export |
| POST | `/owner/finance/costs/{cid}/void` | Entries are never edited or deleted: a wrong one is voided with a reason and stays visible in the history. |
| GET | `/owner/finance/orders/{oid}` | Order Finance |
| POST | `/owner/finance/orders/{oid}/costs` | Add Cost |
| PUT | `/owner/finance/orders/{oid}/price` | Set Price |
| GET | `/owner/finance/profitability` | Profitability |
| GET | `/owner/finance/revenue-expenses` | Revenue Expenses |
| GET | `/owner/inventory` | Inventory |
| GET | `/owner/overview` | Overview |
| GET | `/owner/quality` | Quality |
| GET | `/owner/security/login-failures` | Login Failures |
| GET | `/owner/utilisation` | Utilisation |

## performance

| Method | Path | Summary |
|---|---|---|
| POST | `/achievements/award` | Award |
| POST | `/achievements/evaluate` | Evaluate |
| GET | `/achievements/me` | My Achievements |
| GET | `/dashboard/intelligence` | Intelligence Dashboard |
| GET | `/leaderboards` | Leaderboards |
| GET | `/performance/me` | My Performance |
| GET | `/performance/users/{uid}` | User Performance |

## process-templates

| Method | Path | Summary |
|---|---|---|
| GET | `/process-templates` | List Templates |
| POST | `/process-templates` | Create Template |
| PATCH | `/process-templates/{tid}` | Edits only change the template. Components that already used it keep their own steps and history. |

## production

| Method | Path | Summary |
|---|---|---|
| GET | `/employees/workload` | Eligible employees (for a stage, if given) with open-task count and XP, in the order auto-assign would pick them. |
| GET | `/settings/auto-assign` | Get Auto Assign |
| PUT | `/settings/auto-assign` | When ON, newly created tasks (new components, imports, duplicated orders, added stages) are assigned automatically. |
| GET | `/settings/require-machine` | Get Require Machine |
| PUT | `/settings/require-machine` | Owner switch: production entries on machine stages must say which machine was used. |
| POST | `/sync/batch` | Replay operations a phone queued while offline. Each op is validated by the SAME rules as a live call |
| GET | `/sync/notifications` | After reconnecting, a phone asks for everything it missed: GET /sync/notifications?since_id=<last id seen>. |
| GET | `/tasks` | List Tasks |
| POST | `/tasks/auto-assign` | Assign every UNASSIGNED task (optionally limited to one order / stage / list of tasks) to the least-busy eligible |
| GET | `/tasks/available` | AVAILABLE TASKS: unassigned tasks this employee is eligible for, most urgent first. |
| POST | `/tasks/bulk-progress` | Bulk Progress |
| GET | `/tasks/department` | v4.1: every open task of the processes this employee is eligible for - whoever else already works on it. |
| GET | `/tasks/mine` | My Tasks |
| POST | `/tasks/{tid}/assign` | Assign |
| POST | `/tasks/{tid}/block` | Block |
| POST | `/tasks/{tid}/cancel` | Cancel |
| POST | `/tasks/{tid}/claim` | Atomic self-assignment; a concurrent claim by someone else gets 409. |
| GET | `/tasks/{tid}/colleagues` | Task Colleagues |
| POST | `/tasks/{tid}/complete` | Complete |
| GET | `/tasks/{tid}/departments` | V4.2: departments this one task was opened to (besides the process's own). |
| PUT | `/tasks/{tid}/departments` | V4.2: let another department take this ONE task too (adds access; the normal eligibility stays). Reason required. |
| DELETE | `/tasks/{tid}/departments/{department_id}` | V4.2: take that department's extra access away again. Anyone who already took part stays a participant. |
| POST | `/tasks/{tid}/hold` | Hold |
| POST | `/tasks/{tid}/join` | v4.1: take part in a department task (also what 'claim' does when someone already leads it). Permanent: there is no leave. |
| GET | `/tasks/{tid}/logs` | Append-only activity history of a task step. Readable by managers (orders.read) and by everyone who may work on it (v4.1). |
| GET | `/tasks/{tid}/participants` | Task Participants |
| POST | `/tasks/{tid}/progress` | Progress |
| POST | `/tasks/{tid}/report-issue` | Report Issue |
| PATCH | `/tasks/{tid}/schedule` | Schedule |
| POST | `/tasks/{tid}/share` | v4.1: a participant (or manager) brings another eligible department member onto the task. |
| POST | `/tasks/{tid}/start` | Start |

## reports

| Method | Path | Summary |
|---|---|---|
| GET | `/reports` | List Reports |
| GET | `/reports/{kind}` | Report |

## sheet-inventory

| Method | Path | Summary |
|---|---|---|
| GET | `/sheet-inventory` | Stock List |
| POST | `/sheet-inventory/issue` | Issue sheets from the store to a department (optionally against an order/component). Needs a live connection: |
| POST | `/sheet-inventory/return` | Return Stock |
| GET | `/sheet-inventory/specs` | Everything the ADD SHEET STOCK form needs for its dropdowns: families -> grades -> thicknesses, sizes, locations. |
| POST | `/sheet-inventory/stock` | Add Stock |
| POST | `/sheet-inventory/{item_id}/adjust` | Corrections are NEW ledger rows (adjust_in / adjust_out); history is never edited. |
| GET | `/sheet-sizes` | List Sizes |
| POST | `/sheet-sizes` | Create Size |
| PATCH | `/sheet-sizes/{sid}` | Patch Size |

## skills

| Method | Path | Summary |
|---|---|---|
| POST | `/skills/assessments` | Assess |
| GET | `/skills/assessments/{uid}` | Assessments |
| GET | `/skills/me` | My Skills |
| GET | `/skills/overrides` | Overrides |
| GET | `/skills/recommendations` | Recommendations |
| GET | `/skills/requirements` | Requirements |
| PUT | `/skills/requirements/{process_id}` | Put Requirement |
| GET | `/skills/users/{uid}` | User Skills |
| GET | `/tasks/{tid}/contributions` | Get Contributions |
| PUT | `/tasks/{tid}/contributions` | Set Contributions |
| POST | `/training` | Add Training |
| GET | `/training/users/{uid}` | Training History |
| POST | `/training/{tid}/complete` | Complete Training |

## storage

| Method | Path | Summary |
|---|---|---|
| GET | `/storage/archive-candidates` | Archive Candidates |
| GET | `/storage/backups` | Backups |
| POST | `/storage/backups/mirror` | Mirror |
| POST | `/storage/backups/restore-test` | Restore Test |
| POST | `/storage/backups/verify` | Verify |
| POST | `/storage/cleanup` | Cleanup |
| GET | `/storage/config` | Get Config |
| PUT | `/storage/config` | Put Config |
| GET | `/storage/dashboard` | Dashboard |
| GET | `/storage/db-health` | Db Health |
| POST | `/storage/db-maintain` | Db Maintain |
| GET | `/storage/duplicates` | Duplicates |
| POST | `/storage/orders/{oid}/archive` | Archive |
| POST | `/storage/orders/{oid}/unarchive` | Unarchive |
| GET | `/storage/runs` | Runs |

## system

| Method | Path | Summary |
|---|---|---|
| GET | `/health` | Health |
| GET | `/status` | Reveals only: is the backend up, can it reach PostgreSQL, which version. No secrets, no paths, no user data. |

## users

| Method | Path | Summary |
|---|---|---|
| GET | `/departments` | List Departments |
| POST | `/departments` | Create Department |
| DELETE | `/departments/{did}` | Remove a department (owner and admin). If it still carries open work (tasks only this department handles) the removal is |
| GET | `/departments/{did}` | Department Detail |
| PATCH | `/departments/{did}` | Rename, describe or (de)activate a department (owner and admin). Employees keep their department when it is deactivated. |
| PUT | `/departments/{did}/members` | Put employees into this department (moving them out of their previous one). Their task history and XP are untouched. |
| DELETE | `/departments/{did}/members/{uid}` | Remove Department Member |
| PUT | `/departments/{did}/processes` | Workflow configuration: which production stages this department handles. Its members become eligible for those stages' tasks. |
| GET | `/permissions` | List Permissions |
| GET | `/roles` | List Roles |
| POST | `/roles` | Create Role |
| PUT | `/roles/{rid}/permissions` | Set Role Permissions |
| GET | `/users` | status: active / deactivated / archived / all. Without it the list excludes archived accounts (they have their own section: |
| POST | `/users` | Create User |
| DELETE | `/users/{uid}` | Permanent removal is only possible for an account that never did anything (e.g. created by mistake). |
| PATCH | `/users/{uid}` | Update User |
| POST | `/users/{uid}/archive` | Move a DEACTIVATED account to the Archived Employees section. Nothing is deleted: history stays attached to the same account. |
| POST | `/users/{uid}/award-xp` | Extra credits for an employee who is working better. Recorded in an append-only table. |
| POST | `/users/{uid}/deactivate` | Deactivate |
| GET | `/users/{uid}/deletion-check` | Why can / can't this account be permanently deleted? Nothing is changed. |
| GET | `/users/{uid}/profile` | Everything about one employee on one page: identity, XP/level/streak, output by period, quality, daily trend, |
| POST | `/users/{uid}/reactivate` | Reactivate |
| POST | `/users/{uid}/unarchive` | Back to the normal list, still deactivated (use reactivate to restore access). |
| GET | `/users/{uid}/xp-awards` | Xp Awards |

## workspaces

| Method | Path | Summary |
|---|---|---|
| GET | `/workspaces/handover/{cid}` | Per required step of one component: how many pieces it has received, done, and may still do right now. |
| GET | `/workspaces/mine` | Mine |
| PUT | `/workspaces/processes/{pid}` | Set Process Workspace |
| PUT | `/workspaces/users/{uid}/titles` | Extra job titles (roles) for an employee, on top of their primary job title. |
| GET | `/workspaces/{key}/jobs` | Jobs |

