# System Architecture

```
 Phones (Flutter app)  --Wi-Fi / VPN-->  FastAPI server  -->  PostgreSQL 16
   owner / admin / employee               REST + WebSocket     (single source of truth)
   offline queue (SQLite)                 JWT sessions         immutable ledgers
```

![architecture](architecture.png)

## Server layers (`Factory_Server/app`)
`api/` (HTTP, permissions) -> `services/` (business rules) -> `models/` (SQLAlchemy) -> PostgreSQL.
All important rules are validated on the server; the app never calculates stock or production totals that matter.

## App layers (`lib/`)
`core/` (pure Dart: API client, models, forms, offline queue, sync engine, Excel decision logic - no Flutter imports) ->
`data/` (http, SQLite, secure storage, WebSocket, draft store) -> `state/app_state.dart` -> `features/*` screens, `ui/*`.

## Key design decisions
- **Data-driven**: processes, materials, grades, thicknesses, sheet sizes, templates, job titles, departments, machines are rows.
- **Append-only ledgers** (database triggers forbid UPDATE/DELETE): `inventory_transactions`, `production_logs`,
  `workflow_history`, `xp_awards`. Corrections are new rows.
- **Atomic claiming**: user row lock, then task row lock (`services/assignment.py::claim_task`).
- **Transactions**: every request uses `Depends(get_db, scope="function")` so the commit happens before the response is sent.
- **Stock changes only** through `services/inventory.py::post_transaction` (row lock + ledger row).
- **Offline**: only production entries (start / progress / issue) are queued on the phone with a unique `client_op_id` and
  replayed through `POST /sync/batch` (`applied | duplicate | rejected`). Inventory, orders, Excel and admin actions need
  a live connection by design.
- **Realtime**: WebSocket `/ws?token=`; events are filtered by permission and sent after commit.
- **Auth**: JWT access (30 min) + refresh (14 days) bound to a server session; deactivation revokes at once;
  5 failed logins lock the account for 15 minutes; login rate limit 10/min.

## Product hierarchy mapping
Spec term -> database: **Order** = `orders`; **Product** = `suborders`; **Sub-product / component** = `components`;
**Manufacturing process** = `component_processes`; **Task** = a process step assigned to an employee.
(The existing tables were kept so no production data had to move.)


## V2.3
The XP ledger, corrections, skills, performance and intelligence modules were added inside the same server and database. See guide 34 for the architecture and data flow of the new modules.

## V3.0 additions
New server modules: `services/drawings.py` + `api/drawings.py` (Drawing Vault), `services/workspaces.py` + `api/workspaces.py` (role workspaces),
`services/storage_guardian.py` + `api/storage.py`, `services/owner_analytics.py` + `api/owner.py`, `web/owner/` (console). See guide 42 and
`diagrams/architecture.png`, `diagrams/v3_workflow.png`.
