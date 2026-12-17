# Permissions Matrix

> Generated from the V4.1.0 source code by `tools/gen_reference.py`. Do not edit by hand: change the code and regenerate.

Default roles at installation. Roles are data: the owner can create custom roles and change grants (except the owner role, which always holds every **business** permission). **Developer permissions (`dev.*`) are technical and separate**: the owner and admin roles do not receive them automatically, and the developer role holds no business permission.

| Role | Rank |
|---|---|
| owner | 100 |
| admin | 80 |
| developer | 90 |
| employee | 10 |

| Permission | Meaning | owner | admin | developer | employee |
|---|---|---|---|---|---|
| `audit.read` | View audit logs | x |  |  |  |
| `dashboard.owner` | Owner dashboard | x | x |  |  |
| `dev.api` | Developer: API Explorer (list routes, perform restricted GET probes) |  |  | x |  |
| `dev.database` | Developer: read-only Database Inspector and integrity checks |  |  | x |  |
| `dev.errors` | Developer: view the Error Centre (redacted diagnostics) |  |  | x |  |
| `dev.health` | Developer: view system health, versions, background tasks and emergency diagnostics |  |  | x |  |
| `dev.maintenance` | Developer: run health checks, trigger backups, inspect backups and the drawing scanner |  |  | x |  |
| `dev.network` | Developer: Network Monitor (Tailscale status, reachability) |  |  | x |  |
| `dev.service` | Developer: restart the backend service (confirmation + audit required) |  |  | x |  |
| `drawings.manage` | Manage drawing folders, scan/index PDFs, confirm metadata, link drawings to components | x | x |  |  |
| `employees.award` | Give bonus XP (extra credits) to employees | x | x |  |  |
| `employees.read` | View employees | x | x |  |  |
| `employees.write` | Create/modify employees | x | x |  |  |
| `finance.read` | View order profitability, revenue and cost entries (owner) | x |  |  |  |
| `finance.write` | Enter customer prices and cost entries, void wrong entries (owner) | x |  |  |  |
| `inspection.record` | Record inspection results (employees eligible for an Inspection process may inspect without it) | x | x |  |  |
| `inventory.read` | View inventory and history | x | x |  |  |
| `inventory.write` | Add/remove/reserve/transfer stock | x | x |  |  |
| `jobtitles.write` | Create/edit job titles and link them to stages | x | x |  |  |
| `labels.print` | Generate QR cutout labels for orders | x | x |  |  |
| `machines.read` | View machines | x | x |  | x |
| `machines.report` | Report machine faults | x | x |  | x |
| `machines.write` | Register/modify machines, maintenance | x | x |  |  |
| `materials.configure` | Configure materials, grades, thicknesses and sheet sizes | x | x |  |  |
| `notifications.send` | Send messages to users | x | x |  |  |
| `orders.import` | Bulk import from Excel/CSV | x | x |  |  |
| `orders.read` | View companies, orders, components | x | x |  | x |
| `orders.write` | Create/modify orders, suborders, components | x | x |  |  |
| `production.correct` | Approve / apply corrections to production entries and review anomaly flags | x | x |  |  |
| `production.overproduce` | Allow quantities above required | x | x |  |  |
| `production.update_any` | Update production on any task in scope | x | x |  |  |
| `production.update_own` | Update production on own assigned tasks | x | x |  | x |
| `production.verify` | Verify quality so pending XP is released | x | x |  |  |
| `reports.read` | Generate and export reports | x | x |  |  |
| `skills.assess` | Assess employee skills, record training, set shared-task contributions | x | x |  |  |
| `storage.manage` | Storage Guardian: dashboard, clean-up runs, thresholds, backups verification, archiving, DB maintenance | x | x |  |  |
| `system.configure` | Roles, permissions, departments, materials, backups | x |  |  |  |
| `tasks.assign` | Assign tasks to employees | x | x |  |  |
| `tasks.auto_assign` | Run and configure automatic job assignment | x | x |  |  |
| `tasks.claim` | Claim eligible unassigned tasks for yourself | x | x |  | x |
| `users.deactivate` | Deactivate or reactivate accounts | x | x |  |  |
| `users.delete` | Permanently delete accounts that never had any activity | x | x |  |  |
| `workflow.configure` | Add/rename/reorder/disable processes | x | x |  |  |
| `workflow.override` | Override process dependencies | x | x |  |  |
| `xp.adjust` | Give audited XP adjustments / bonus XP | x | x |  |  |
| `xp.configure` | Change XP weights, XP mode and complexity rules | x |  |  |  |
