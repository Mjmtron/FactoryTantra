# Changelog

Version naming: **V4.0** = server 4.0.0, desktop 4.0.0, Android 4.0.0+40, database schema 0017. V4.0 upgrades V3.1 (server 3.1.1). Earlier history is condensed below; nothing else carries its own version list.

## V4.0 (this release): upgrade of V3.1
**New**
- **Developer role** (distinct role; technical `dev.*` permissions only; no finance, no order editing; owner and admin do not receive them automatically) and a **Developer Console** on desktop and Android: system health with real metrics, emergency diagnostics with recommendations, Error Centre (redacted, request IDs), API Explorer (GET-only, as yourself), read-only Database Inspector and integrity checks, Network Monitor (Tailscale state only when verified), Maintenance (backup, restart, service log, drawing scanner), Versions. Public `/status` for diagnosing from a phone without signing in.
- **Desktop application** (React, TypeScript, Vite, Tailwind, shadcn-pattern components, Recharts) served by FastAPI at `/desktop/`: all required sections, role-based navigation, secure session (HttpOnly SameSite=Strict cookie, in-memory token, CSRF header, revocation on sign-out). Browser sign-in now works for every role.
- **Owner profile:** owners and developers have no task preferences (API answers 422), are excluded from assignment, XP and performance.
- **Employees:** Deactivate, Reactivate, **Archive** (Archived Employees list) and permanent Delete with a pre-check that explains why deletion is blocked; the last active owner is protected.
- **Drawing Vault:** server-side folder browser limited to `DRAWING_ALLOWED_ROOTS`, administrator-managed company/product/variant aliases, folder-hierarchy matching with narrowing, mismatch protection and approval, persisted scan summary, unmatched-drawings list.
- **Windows start-up:** `service_runner.py` supervisor (single instance, waits for PostgreSQL, restarts the backend after crash/hang/Developer restart, clean shutdown, state and logs) and PowerShell scripts `install_service.ps1`, `uninstall_service.ps1`, `start_server.ps1`, `stop_server.ps1`, `restart_server.ps1`, `server_status.ps1`, `health_check.ps1` (old script names are wrappers).
- **Help Centre:** one shared JSON library (36 guides, 8 walkthroughs), role-filtered API, in-app screens on desktop and Android, contextual Help buttons, search by feature/problem/error message.
- **Documentation consolidated** into one structure (see [README](README.md)); reference documents are generated from the code.
**Changed**
- `GET /users` excludes archived accounts unless `?status=` says otherwise. Developer passwords need 12+ characters with letters and digits (create, promote, change). Browser sign-in gate: "has at least one permission" instead of "owner dashboard permission". Server version 4.0.0 everywhere; apps report their version to the server.
- Fixed: the old Android system-health screen showed a hardcoded app version.
**Database:** migration 0017, additive (`error_events`, `drawing_aliases`, `users.deactivated_at`, `users.archived_at`). Verified on a database built by the unmodified V3.1 code: all 62 tables and 373 rows identical after the upgrade.
**Not done / not verified:** see [Known Limitations](08_Reports/Known_Limitations.md) (Windows scripts and Task Scheduler start-up, Tailscale, and all Android V4.0 code were not executed in the build environment).

## History (V2.1 - V3.1.1, condensed)
- **3.1.1** whole-order / selected-parts / single-part stage updates (transactional, dry run, idempotent); order board, overview and readable timeline; **order-based XP** (one milestone per order+stage, split by contribution); automatic handover with previous-stage context; **QR cutout labels** (one per part, unguessable tokens) and append-only inspections; Drawing Vault folder validation, order folders, per-order availability; Excel: blank bending cell = not required, `bending_default`. Whole-order processes count as one task for workload limits; grouped notifications.
- **3.1** fixed order deletion leaving sub-orders behind (orders without protected history are erased in one transaction; archived orders release their numbers); **per-part bending** (`components.bending_required`, Excel bending-column detection and value normaliser, unclear values need a decision); order detail with parts and progress. Migration 0015.
- **3.0** Drawing Vault (PDF indexing, change detection, links, access rules), department workspaces, Storage Guardian (dashboard, retention, verified/mirrored backups, VACUUM maintenance), owner analytics and the Owner Console, order finance (owner only), upgrade rehearsal script. Migrations 0011-0014. 3.0.1: installer fix for an existing PostgreSQL role with a changed password.
- **2.3** Adaptive Workforce Intelligence: permanent XP ledger, adaptive XP engine with owner-configurable weights, corrections with XP reversal, anomaly flags, skills and assessments, shared tasks, performance and achievements, leaderboards. Migrations 0009-0010.
- **2.2** fixes (Mark-all-read red box, layout overflows, auto-assignment ignoring default tasks); notification delete/edit/unsend. Migration 0008.
- **2.1** exactly three roles (supervisor accounts converted to employee in place, history kept), employee availability and task preferences, self-service claiming, rewritten assignment engine. Migration 0004 onward.
