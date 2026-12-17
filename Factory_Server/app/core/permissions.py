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
}

_ALL = set(ALL_PERMISSIONS)
DEFAULT_ROLES = {
    # name: (rank, permissions)
    "owner": (100, _ALL),
    "admin": (80, _ALL - {"system.configure", "users.deactivate", "audit.read"}),
    "supervisor": (50, {"orders.read", "inventory.read", "employees.read", "tasks.assign", "production.update_any",
                        "production.update_own", "machines.read", "machines.report", "reports.read",
                        "notifications.send"}),
    "worker": (10, {"orders.read", "production.update_own", "machines.read", "machines.report"}),
}
