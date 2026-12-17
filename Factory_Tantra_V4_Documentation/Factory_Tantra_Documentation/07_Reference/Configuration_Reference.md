# Configuration Reference

Every setting is an environment variable / `.env` line: the generated list with defaults is [Environment Variables](Environment_Variables.md). This page explains the choices that matter.

| Decision | Setting | Guidance |
|---|---|---|
| Secret and database | `SECRET_KEY`, `DATABASE_URL` | generated at install; keep private; changing `SECRET_KEY` signs everyone out |
| Drawing library | `DRAWING_ALLOWED_ROOTS` | `;`-separated approved folders, e.g. `D:\Factory Tantra\Ref PDF`. Required for **Browse Drawing Library**; also limits where folders can be registered. Empty = browsing disabled, registration accepts any readable folder an administrator names |
| Drawing scan | `DRAWING_SCAN_MINUTES` | 30 default; 0 = only on demand. `DRAWING_CHECK_TIMEOUT_S` (5) stops a dead network share from hanging a scan |
| Backups | `BACKUP_SECONDARY_DIR`, `RETENTION_BACKUPS_KEEP`, `SG_REQUIRE_BACKUP_HOURS` | always configure a second location; keep >= 14; clean-up requires a verified backup younger than 48 h |
| Browser sessions | `WEB_SESSION_HOURS` (12), `WEB_REQUIRE_HTTPS` | set `WEB_REQUIRE_HTTPS=true` when serving through Tailscale Serve / a proxy so plain-http browser sign-in is refused |
| Developer restart | `ALLOW_SERVICE_RESTART`, `SERVICE_NAME` | `true` only when running under the installed service that restarts the process |
| Limits | `RATE_LIMIT_LOGIN` (10/minute), `RATE_LIMIT_DEFAULT` (300/minute), `MAX_UPLOAD_MB` (25) | defaults are sensible for a factory |
| CORS | `CORS_ORIGINS` (`*`) | the desktop app is same-origin and needs no CORS; narrow this if the API is reached from other origins |
| Retention | `RETENTION_*`, `SG_*` | see [Storage Management](../05_Maintenance/Storage_Management.md); production/inventory/XP ledgers are never cleaned |

Runtime-adjustable (owner/admin through the app, stored in the database): storage thresholds (`PUT /storage/config`), XP mode and order-XP formula (`xp.configure`), automatic task assignment, machine-required-on-entry. Role permissions are data (owner).
