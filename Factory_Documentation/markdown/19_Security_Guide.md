# Security Guide

## What is implemented (and where)
| Control | Implementation |
|---|---|
| Passwords | bcrypt (cost 12 default), never stored or logged in plain text (`core/security.py`). Temporary passwords force a change at first login. Minimum 8 characters. |
| Authentication | JWT access (30 min) + refresh (14 days) tied to a **server-side session**; logout and deactivation revoke immediately (`api/deps.py`) |
| Brute force | 10 login attempts/minute per address (429); account lock for 15 minutes after 5 failures (423); identical error for unknown user / bad password / deactivated |
| Authorisation | Permission codes per role, checked on **every** endpoint; task ownership and department scope enforced in services |
| Rank rule | A user can never create or modify an account at or above their own rank (only the owner can manage admins) |
| Deactivation | Owner and administrators can deactivate employees (never the owner, never themselves); sessions end immediately; unfinished tasks return to the pool; history stays |
| Account deletion | Only accounts with no history can be deleted; anyone else is deactivated so records keep their author |
| Bonus XP | Recorded in an append-only table with who/when/why; limited to 1-10,000 per award; needs `employees.award` |
| Input validation | Pydantic schemas with ranges/patterns; SQLAlchemy parameterised queries (no string-built SQL) |
| Uploads | Extension allow-list, size cap, magic-byte check for PDF/PNG/JPG/XLSX, random stored file names (client names never used on disk), downloads require login |
| Immutable records | DB triggers forbid UPDATE/DELETE on inventory, production and workflow ledgers; CHECK constraints stop impossible stock |
| Audit | `audit_logs` records logins, user/role changes, assignments, deactivation, uploads, imports, material reservations, process changes |
| Rate limiting | `slowapi`: default 300/min per address, login 10/min (configurable in `.env`) |
| Secrets | `.env` (mode 600 from the installer); database credentials are never sent to or stored in the app; the app stores only tokens in Android Keystore (`flutter_secure_storage`) |
| Network | PostgreSQL listens on localhost only (default) and is **not** published in `docker-compose.yml`; CORS configurable |
| Backups | Nightly zip of database + files (`scripts/backup.py`), restore is transactional with an automatic safety backup |

## What you must do
1. Replace every default/demo password. Delete `seed.sample_data` demo users (or deactivate them) before real use.
2. Keep `SECRET_KEY` and `.env` private and out of backups you share.
3. Do **not** expose port 5432 to the internet. Prefer WireGuard; do not expose port 8000 directly (`03_Remote_Access_Guide`).
4. Use HTTPS if traffic ever leaves a trusted network/VPN. Remove `usesCleartextTraffic` from the app manifest when you do.
5. Run the server as a normal user (the systemd unit does) - not root/Administrator interactively.
6. Keep the OS, PostgreSQL and Python packages updated; re-run `pip install -r requirements.txt` after reviewing changes.
7. Copy backups **off the machine** (external drive / another PC) regularly; test a restore twice a year.
8. When someone leaves: deactivate their account the same day; if their phone is lost also remove its VPN key.
9. Give people the least privilege: create custom roles instead of making everyone an administrator.

## Known security limitations
- Rate limiting is per client IP address held in memory (resets when the server restarts).
- No two-factor authentication.
- No per-record "who can see which order" rules: anyone with `orders.read` (all employees by default) can read all orders and company contacts. Remove `orders.read` from a custom employee role if that is a concern (the employee task list still works).
- Tokens are HS256 JWTs with one shared secret; rotating `SECRET_KEY` logs everyone out.
- The audit log can be viewed only through the database/API (`audit.read` permission has no app screen yet).
- Uploaded files are not virus-scanned.
- `ALLOWED_UPLOAD_EXT` includes `.dxf/.dwg`, which are not content-checked.


## V2.3
New permissions are least-privilege: `xp.configure` is owner-only; employees cannot change their own XP, skills or flags. `xp_transactions` and `skill_assessments` cannot be edited or deleted even by the application (database triggers). Employee performance, skills, XP and training are visible to the employee and to holders of `reports.read` / `skills.assess` / `production.correct` only. Every XP configuration change, adjustment, assessment, correction decision, override and achievement award is written to the audit log.

## V3.0 security additions
* **Browser sessions** (`/auth/web/login`, `/refresh`, `/logout`): the refresh token is an **HttpOnly, SameSite=Strict** cookie (`Secure` over https) scoped to `/auth/web`; the page keeps only a 30-minute access token in memory; refresh and logout need the header `X-Tantra-Web: 1`; sessions end after `WEB_SESSION_HOURS` (12); staff without `dashboard.owner` are refused; `WEB_REQUIRE_HTTPS=true` refuses plain-http sign-in except on the server itself.
* **Failed sign-ins are audited** (typed username, address, reason - never the password): `GET /owner/security/login-failures` (owner) groups them; 5 wrong passwords lock the account for 15 minutes; login is rate-limited per address (`RATE_LIMIT_LOGIN`).
* **Headers:** `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, HSTS over https; the console page has a strict Content-Security-Policy (no inline scripts / styles, `frame-ancestors 'none'`) and `Cache-Control: no-store`.
* **Drawings:** the phone never receives a server path; files are served by id after an access check; the resolved path must stay inside its registered folder.
* **Owner-only finance**, CSV formula-injection guard, audit of exports, prices and costs.
* **Network:** PostgreSQL localhost only; firewall rules and the internet-facing proxy that publishes only the console routes are in the Remote Owner Access ZIP. Audit rows are kept by default (`RETENTION_AUDIT_DAYS=0`).
* **Not covered:** two-factor authentication, IP allow-listing inside the application (do it in the proxy / firewall), penetration testing.
