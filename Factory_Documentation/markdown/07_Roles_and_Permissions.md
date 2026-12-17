# Roles and Permissions

Exactly three roles: **Owner** (rank 100), **Admin** (80), **Employee** (10). The Supervisor role no longer exists.

| Role | What they do |
|---|---|
| Owner | Everything, including permissions, audit history, System Health, backups, the "require machine" rule |
| Admin | Employees, orders, inventory, production, reports, task assignment, Excel imports, departments, materials / sheet sizes |
| Employee | Personal dashboard, assigned tasks, available tasks (claim), production updates, history, notifications, own profile |

## Rank rules
- An admin can never edit, deactivate or change the role of the owner or another admin, and cannot give anyone a role at or
  above their own rank. Role and permission editing needs `system.configure` (owner only).
- An employee can update production only on tasks assigned to them and can edit only their own name, username and phone.

## Permissions (generated from `app/core/permissions.py`)
| Permission | Meaning | Owner | Admin | Employee |
|---|---|:-:|:-:|:-:|
| `audit.read` | View audit logs | yes | - | - |
| `dashboard.owner` | Owner dashboard | yes | yes | - |
| `employees.award` | Give bonus XP (extra credits) to employees | yes | yes | - |
| `employees.read` | View employees | yes | yes | - |
| `employees.write` | Create/modify employees | yes | yes | - |
| `inventory.read` | View inventory and history | yes | yes | - |
| `inventory.write` | Add/remove/reserve/transfer stock | yes | yes | - |
| `jobtitles.write` | Create/edit job titles and link them to stages | yes | yes | - |
| `machines.read` | View machines | yes | yes | yes |
| `machines.report` | Report machine faults | yes | yes | yes |
| `machines.write` | Register/modify machines, maintenance | yes | yes | - |
| `materials.configure` | Configure materials, grades, thicknesses and sheet sizes | yes | yes | - |
| `notifications.send` | Send messages to users | yes | yes | - |
| `orders.import` | Bulk import from Excel/CSV | yes | yes | - |
| `orders.read` | View companies, orders, components | yes | yes | yes |
| `orders.write` | Create/modify orders, suborders, components | yes | yes | - |
| `production.overproduce` | Allow quantities above required | yes | yes | - |
| `production.update_any` | Update production on any task in scope | yes | yes | - |
| `production.update_own` | Update production on own assigned tasks | yes | yes | yes |
| `reports.read` | Generate and export reports | yes | yes | - |
| `system.configure` | Roles, permissions, departments, materials, backups | yes | - | - |
| `tasks.assign` | Assign tasks to employees | yes | yes | - |
| `tasks.auto_assign` | Run and configure automatic job assignment | yes | yes | - |
| `tasks.claim` | Claim eligible unassigned tasks for yourself | yes | yes | yes |
| `users.deactivate` | Deactivate or reactivate accounts | yes | yes | - |
| `users.delete` | Permanently delete accounts that never had any activity | yes | yes | - |
| `workflow.configure` | Add/rename/reorder/disable processes | yes | yes | - |
| `workflow.override` | Override process dependencies | yes | yes | - |

Owner edits to a role's permissions are never overwritten by later updates (defaults apply only on first creation, plus one-time
grants for new permissions: `tasks.claim` and `materials.configure` were granted once to admin / employee on upgrade).

## Migration of supervisors
Migration `0004` converts every supervisor account to an employee and keeps identity, department, job title, tasks,
production history and XP. Supervisor-specific permissions were removed everywhere; their tests were rewritten.


## XP rules (V2.2)
* **Owner: no XP, level, rank or streak** (hidden in the app and left out of leaderboards; bonus XP cannot be given to the owner).
* **Administrator**: earns +5 XP for each task assigned (manual or automatic) and +3 XP for each manual stock update (add, remove, adjust, issue, return, transfer), at most 150 XP per day (`services/xp_awards.py`).
* **Employee**: production XP as before (pieces, quality, streaks, achievements).


## V2.3 permissions
`production.correct`, `production.verify`, `xp.adjust`, `skills.assess` (admin and owner), `xp.configure` (owner only). Details and meaning: guide 38. Employees never hold them: they can request corrections of their own entries and read their own XP, skills, performance and training without any extra permission.

## V3.0 permissions
| Code | Default holders | Allows |
|---|---|---|
| `drawings.manage` | admin, owner | register folders, scan, search the vault, confirm metadata, link drawings |
| `storage.manage` | admin, owner | Storage Guardian dashboard, clean-up, backups verification / mirror, archiving |
| `finance.read`, `finance.write` | **owner only** | prices, cost entries, profitability, revenue / expenses |
Existing permissions decide the rest: `dashboard.owner` for the console analytics, `workflow.configure` for skipping steps, `audit.read` for login-failure monitoring, `system.configure` for DB maintenance and restore test.
Workers see a part's drawing only for parts assigned to them, worked on by them, or open jobs they may claim (`tasks.claim`).
