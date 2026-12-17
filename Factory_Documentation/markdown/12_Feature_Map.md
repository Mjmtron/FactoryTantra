# Feature-to-File Map

Backend paths are under `Factory_Server/`, Flutter paths under `Android_Studio_Project/lib/features/` unless a folder is shown.

| Feature | Backend file(s) (`app/...` unless noted) | Database table(s) | Flutter screen / file |
|---|---|---|---|
| Login / sessions / users | api/auth.py, api/users.py, core/security.py, api/deps.py | users, user_sessions, employees | login_screen.dart, team_screen.dart (People) |
| Roles & permissions | core/permissions.py, api/users.py (roles) | roles, permissions, role_permissions | (API only) - navigation in home_shell.dart |
| Departments | api/users.py | departments, department_processes | team_screen.dart (add department) |
| Companies | api/orders.py | companies | orders_screen.dart (new order dialog) |
| Orders / suborders | api/orders.py | orders, suborders | orders_screen.dart, order_detail_screen.dart |
| Components | api/orders.py | components | order_detail_screen.dart, component_sheet.dart |
| Order duplication | api/orders.py::duplicate_order | orders, suborders, components, component_processes | order_detail_screen.dart (Duplicate) |
| Bulk Excel/CSV import | api/imports.py, services/importer.py | orders, suborders, components | orders_screen.dart (Import) |
| Manufacturing stages (definitions) | api/catalog.py (processes), services/bootstrap.py | processes | workflow_screen.dart |
| Per-component workflow | services/workflow.py, api/orders.py (workflow/*) | component_processes, workflow_history | component_sheet.dart |
| Task assignment | services/production.py::assign_step, api/production.py | component_processes | task_board_screen.dart |
| Task cards & actions | api/production.py, services/production.py | component_processes | worker_home_screen.dart, task_card.dart |
| Progress update (single) | services/production.py::update_progress | production_logs, component_processes | progress_sheet.dart |
| Bulk progress update | services/production.py::bulk_update, api/production.py | production_logs | bulk_update_screen.dart |
| Offline sync | api/production.py (/sync/batch, /sync/notifications) | production_logs.client_op_id | core/sync/sync_engine.dart, data/sqlite_store.dart, sync_status_screen.dart |
| Inventory items & ledger | services/inventory.py, api/inventory.py | inventory_items, inventory_transactions, inventory_categories | inventory_screen.dart |
| Materials | api/catalog.py | materials | (API only) |
| Reservations / shortages | services/inventory.py::check_and_reserve | material_reservations | order_detail_screen.dart (Reserve), owner_dashboard_screen.dart |
| Machines & downtime | api/catalog.py (machines) | machines, machine_maintenance, machine_downtime | team_screen.dart (Machines) |
| Notifications | services/notify.py, api/notifications.py, services/deadlines.py | notifications | notifications_screen.dart |
| Real-time (WebSocket) | ws/hub.py, services/events.py, core/db.py, api/notifications.py (/ws) | - | data/realtime_service.dart, state/app_state.dart |
| Owner dashboard | api/dashboard.py | (aggregates) | owner_dashboard_screen.dart |
| XP / levels / achievements | services/xp.py, services/production.py::_award, api/dashboard.py | employees, achievements, user_achievements | worker_home_screen.dart, leaderboard_screen.dart |
| Reports + exports | services/reports.py, api/reports.py | (queries) | reports_screen.dart |
| Attachments / drawings | api/files.py | attachments | attachments_sheet.dart |
| Audit log | services/audit.py | audit_logs | (API/DB only) |
| Backup / restore | scripts/backup.py, scripts/restore.py | (whole DB + storage/attachments) | - |
| Install / run | scripts/install.sh|ps1, start|stop|restart|health, deploy/tantra.service, Dockerfile | - | tool/bootstrap.sh|ps1 |

Test files: `tests/test_auth.py`, `test_inventory.py`, `test_production.py`, `test_integration.py`, `test_misc.py`; app: `test/*.dart`, `tool/verify_core.dart`.
