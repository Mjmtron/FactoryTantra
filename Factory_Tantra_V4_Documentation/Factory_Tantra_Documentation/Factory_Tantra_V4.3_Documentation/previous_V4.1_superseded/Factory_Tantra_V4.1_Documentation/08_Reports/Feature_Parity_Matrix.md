# Feature Parity Matrix: Backend, Desktop, Android (V4.1)

Principle: **Android is optimised for the shop floor** (employees, scanning, quick updates, drawings), **Desktop is the complete management application** (Owner and Admin). Every desktop module below was checked against the backend endpoints it needs.
Legend: **Full** = complete workflow. **View** = can look, not manage. **-** = not offered (intended). **!** = gap, see Notes.

| Area | Backend | Desktop (V4.1) | Android | Notes |
|---|---|---|---|---|
| Sign-in, sessions, server address | Full | Full | Full | phone asks for the server address |
| Dashboard (owner KPIs) | Full | Full | Full (owner dashboard, system health) | |
| Orders: list, detail, structure, board | Full | Full | Full | |
| Excel import and sync | Full | Full | Full (excel sync) | |
| Production workflow (admin view, assign, schedule) | Full | Full | View + stage screen | assignment to a *department* is by process mapping (see Departments) |
| My Work: take / join / progress / hold / report problem | Full | Full | Full (task board, available tasks, progress, bulk update) | V4.1: shared work on all three |
| Team & history of a task, share with colleague | Full | Full | Full (Team sheet) | new in V4.1; Android part untested (no Flutter SDK) |
| Worker availability | Full | - | Full | phone only by design |
| Scanning (order / part QR) | Full | - | Full (scan, part scan) | phone only by design |
| QR label printing | Full | Full | - | desktop prints; phone scans |
| Drawings: worker opens part drawing | Full | Full (Open drawing) | Full (drawing viewer, vault viewer) | shared-work access fixed in V4.1 |
| Drawing Vault: browse, scan, link, aliases, missing | Full | Full | View of linked drawings | |
| Departments: create, describe, stages, members, safe delete | Full | Full | - | new in V4.1 |
| Employees / accounts | Full | Full | Full (team, profile, preferences, staff dialogs) | |
| Job titles, skills, training | Full | Full (Employees, Settings) | Full (job titles, skills) | |
| Roles & permissions (owner configures admin) | Full | Full | - | new screen in V4.1 |
| XP: history, achievements, intelligence, settings | Full | Full (My Work card; XP settings under Settings) | Full (awi screens) | pending XP: desktop and API; Android shows history only |
| Corrections (request, decide) | Full | Full | Full (corrections inbox) | desktop screen made actionable in V4.1 |
| Anomalies (review / dismiss) | Full | Full | - | desktop only |
| Rework | Full (list) | View | - | rework is created by inspection / stage updates |
| Inventory: add, edit, in/out, count, history, low stock, export | Full | Full | Full (inventory, stock home) | new desktop screen in V4.1; no stock *value* (no unit prices stored) |
| Sheet management: stock, issue, return, count, history | Full | Full | Full (sheet inventory) | used/remaining shown on desktop |
| Machines: add, edit, status, faults, maintenance, history | Full | Full | - | new in V4.1; faults can be reported by any employee via the API |
| Notifications: read/unread, filter, bulk delete | Full | Full | View + read | unread toggle / bulk are desktop only |
| Reports and analytics | Full | Full | Full | |
| Profitability (owner only) | Full | Full (editable) | - | owner only on every route |
| Audit logs (owner only) | Full | Full (search, filters, paging) | - | |
| Storage management | Full | Full | - | |
| Help centre and tutorials | Full | Full | Full | |
| Developer console | Full | Web console | Full (developer) | |
| Windows service control | Full | Developer console | - | |

## Remaining gaps (honest list)
1. **Android:** the V4.1 shared-work screens were written but never compiled or run. Android does not show pending XP or unread/bulk notification actions.
2. **Rework** is a list on the desktop; creating rework is done by inspection and stage updates (not by a manual form).
3. **Per-task department override** (choosing one department for a single task when two departments share a stage) was not built; work follows the stage-to-department mapping.
4. **Stock valuation** is not offered because unit prices are not stored.
