"""Permission catalogue and default role grants.

Roles and grants live in the DB (roles / role_permissions). This file only seeds sensible defaults on first
start; afterwards the owner can change grants via the API without touching code.
"""
ALL_PERMISSIONS = {
    "orders.read": "View companies, orders, components",
    "orders.write": "Create/modify orders, suborders, components",
    "orders.import": "Bulk import from Excel/CSV",
    "inventory.read": "View inventory and history",
    "inventory.write": "Add/remove/reserve/transfer stock",
    "employees.read": "View employees",
    "employees.write": "Create/modify employees",
    "users.deactivate": "Deactivate or reactivate accounts",
    "tasks.assign": "Assign tasks to employees",
    "workflow.configure": "Add/rename/reorder/disable processes",
    "workflow.override": "Override process dependencies",
    "production.update_own": "Update production on own assigned tasks",
    "production.update_any": "Update production on any task in scope",
    "production.overproduce": "Allow quantities above required",
    "machines.read": "View machines",
    "machines.write": "Register/modify machines, maintenance",
    "machines.report": "Report machine faults",
    "reports.read": "Generate and export reports",
    "dashboard.owner": "Owner dashboard",
    "notifications.send": "Send messages to users",
    "audit.read": "View audit logs",
    "system.configure": "Roles, permissions, departments, materials, backups",
    "employees.award": "Give bonus XP (extra credits) to employees",
    "jobtitles.write": "Create/edit job titles and link them to stages",
    "tasks.auto_assign": "Run and configure automatic job assignment",
    "users.delete": "Permanently delete accounts that never had any activity",
    "tasks.claim": "Claim eligible unassigned tasks for yourself",
    "materials.configure": "Configure materials, grades, thicknesses and sheet sizes",
    "production.correct": "Approve / apply corrections to production entries and review anomaly flags",
    "production.verify": "Verify quality so pending XP is released",
    "xp.adjust": "Give audited XP adjustments / bonus XP",
    "xp.configure": "Change XP weights, XP mode and complexity rules",
    "skills.assess": "Assess employee skills, record training, set shared-task contributions",
    "finance.read": "View order profitability, revenue and cost entries (owner)",
    "finance.write": "Enter customer prices and cost entries, void wrong entries (owner)",
    "storage.manage": "Storage Guardian: dashboard, clean-up runs, thresholds, backups verification, archiving, DB maintenance",
    "drawings.manage": "Manage drawing folders, scan/index PDFs, confirm metadata, link drawings to components",
    "inspection.record": "Record inspection results (employees eligible for an Inspection process may inspect without it)",
    "labels.print": "Generate QR cutout labels for orders",
}

# V4.0 Developer role: TECHNICAL permissions only. They are kept apart from business permissions: the owner role does
# not receive them automatically, and the developer role holds none of the business permissions (no finance, no order edits).
DEV_PERMISSIONS = {
    "dev.health": "Developer: view system health, versions, background tasks and emergency diagnostics",
    "dev.errors": "Developer: view the Error Centre (redacted diagnostics)",
    "dev.api": "Developer: API Explorer (list routes, perform restricted GET probes)",
    "dev.database": "Developer: read-only Database Inspector and integrity checks",
    "dev.network": "Developer: Network Monitor (Tailscale status, reachability)",
    "dev.maintenance": "Developer: run health checks, trigger backups, inspect backups and the drawing scanner",
    "dev.service": "Developer: restart the backend service (confirmation + audit required)",
}
ALL_PERMISSIONS.update(DEV_PERMISSIONS)

# Roles that run the factory but are not factory-floor employees: no XP, no streaks, no task assignment, no preferences.
NON_FLOOR_ROLES = ("owner", "developer")

_ALL = set(ALL_PERMISSIONS) - set(DEV_PERMISSIONS)

# v4.3: the Developer role runs the factory (orders, production, employees, departments, inventory, sheets, configuration,
# monitoring) EXACTLY like the owner EXCEPT these. Money and irreversible actions stay with the owner, and only the owner can
# assign roles or hand these permissions to anybody (enforced in app/api/users.py, not just hidden in the UI).
OWNER_ONLY_PERMISSIONS = {"finance.read", "finance.write", "users.delete"}
# Exactly three user roles (v2.1): owner, admin, employee. The former "supervisor" and "worker" roles are gone:
# supervisors were converted to employees by migration 0004 and "worker" was renamed "employee".
DEFAULT_ROLES = {
    # name: (rank, permissions)
    "owner": (100, _ALL),
    "admin": (80, _ALL - {"system.configure", "audit.read", "xp.configure", "finance.read", "finance.write"}),
    "developer": (90, set(DEV_PERMISSIONS) | (_ALL - OWNER_ONLY_PERMISSIONS)),
    "employee": (10, {"orders.read", "production.update_own", "machines.read", "machines.report", "tasks.claim"}),
}
