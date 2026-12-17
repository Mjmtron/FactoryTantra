# Authentication and Permissions

## Authentication
- Passwords: bcrypt (cost 12), minimum 8 characters (Developer: 12+ with letters and digits); temporary passwords force a change.
- Tokens: JWT access (30 min) and refresh (14 days) tied to a **server-side session**; logout and deactivation revoke immediately.
- Browser: `/auth/web/login|refresh|logout`; HttpOnly + SameSite=Strict cookie; `X-Tantra-Web: 1` required on refresh and logout; sessions end after `WEB_SESSION_HOURS` (12). Browser sign-in is available to every role that holds at least one permission (V4.0).
- Brute force: 10 login attempts/minute per address (429); 5 wrong passwords lock the account 15 minutes (423); identical message for unknown user / wrong password / deactivated; failed sign-ins are audited.
- Rate limits are per client address held in memory (reset on restart).

## Authorisation
Every endpoint declares a permission (`require("code")`); the server checks it on every request. Roles are data (owner can create/edit roles). **Rank rule:** nobody can create or modify an account at or above their own rank; only the owner manages admins and developers.
- **Owner:** all *business* permissions, always (including new ones). Not `dev.*`.
- **Admin:** everything except system configuration, audit, XP configuration and finance.
- **Employee:** own work, own drawings, notifications.
- **Developer (V4.0):** only `dev.health`, `dev.errors`, `dev.api`, `dev.database`, `dev.network`, `dev.maintenance`, `dev.service`. No finance, no orders, no users. Owners and developers are excluded from XP, streaks, task assignment and preferences.
Matrix: [Permissions Matrix](../07_Reference/Permissions_Matrix.md).

## Tailscale is not authorisation
Being connected to the tailnet only lets a device *reach* the server. Every request still needs a valid login and the role's permission (tested: unauthenticated requests to business, developer, help and owner endpoints answer 401).

## Audit
Sign-ins, role/account changes (deactivate, reactivate, archive, unarchive, delete), imports, drawing links and aliases, backups and **every developer operation** (`dev.backup_*`, `dev.restart*`, `dev.api_probe`, `dev.logs_view`, health/integrity checks) are written to `audit_logs` (owner can read: `audit.read`; kept by default).

## Data protection
Uploads: extension allow-list, size cap, magic-byte check, random stored names, download requires login. Drawings: no server paths to workers; files served by id after an access check; resolved path must stay in its registered folder. Developer APIs redact secrets, tokens, e-mail/phone-like text and directories before anything is stored or shown. Exports neutralise CSV formula injection. PostgreSQL is never exposed.

## Known limits
No two-factor authentication; JWTs share one secret (rotating `SECRET_KEY` signs everyone out); uploaded files are not virus-scanned; no per-order visibility rules.

---
## V4.1 permission audit
`tests/test_v41_permissions.py` classifies every route (321 route/method pairs: 240 permission-gated, 74 login-only, 7 public) and probes them with real Employee and Admin tokens. Findings: only `/health`, `/status` and the login/refresh routes are public; every gated route returns 403 to a role without the permission; every login-only route returns 401 without a token; owner-only areas (`finance.*`, `audit.read`, `xp.configure`, `system.configure`) are closed to Admin and Employee; employees cannot read or change a colleague's records. No hole was found. The test fails if a new route is added without authentication or the right permission. The Owner configures roles with `PUT /roles/{id}/permissions` (needs `system.configure`; audited with added/removed).
