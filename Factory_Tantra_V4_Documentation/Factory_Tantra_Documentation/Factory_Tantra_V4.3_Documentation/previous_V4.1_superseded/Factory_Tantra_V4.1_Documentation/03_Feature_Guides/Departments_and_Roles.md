# Departments, Roles and Permissions

## Departments (Owner and Admin)
**Departments** in the menu lists every department with what it handles, how many people, open work and status. **Manage** opens it:
* **Name and description**, **Active / Inactive**.
* **Production stages this department handles.** This is the department's workflow: its members can see, join and continue tasks of exactly these stages. A new department is useful as soon as it has stages and people.
* **People**: add an employee (this *moves* them from their previous department), or remove them. Moving someone never changes their history or XP.
* **Delete**: refused while open work depends only on this department. The screen asks you to choose another department to **take over** its people, machines and stages, and then deletes. Nothing is lost.
* Deactivating a department with open work is allowed; you get a warning and its members keep seeing the work until it is finished.

## Roles and what each may do
There are three business roles (and a separate Developer role for technical diagnostics only).
| Role | In short |
|---|---|
| **Owner** | everything, including Profitability, Audit Logs, XP rules, Roles & Permissions, System settings |
| **Admin** | runs operations: orders, production, departments, employees, inventory, sheets, machines, quality, drawings, QR labels, reports; **not** Profitability, Audit Logs, XP rules, Roles or System settings (unless the owner grants them) |
| **Employee** | My Work, department tasks, shared tasks, task updates, problem reports, notifications, personal progress |

The exact list per permission is in the [Permissions Matrix](../07_Reference/Permissions_Matrix.md). It is enforced **on the server for every request**, not only by hiding menu items; an automated test checks every route for every role.

## Roles & Permissions screen (Owner only)
Pick **Admin** (or **Employee**), tick or untick any permission, review the "unsaved changes" bar, save. It applies immediately. Owner-only modules (Profitability, Audit, XP rules, System) are marked and cannot be granted until you tick a confirmation. The Owner role itself is fixed. Every change is recorded in the audit log with exactly what was added and removed.

## Audit Logs (Owner)
Search is partial and case-insensitive: "draw" finds drawing events, a user name finds that person's actions, an order number or entity id finds that record. Filter by category (the part before the dot, e.g. `drawings`), user and dates; results are paged. The log is read-only: nothing here can edit or delete a record.
