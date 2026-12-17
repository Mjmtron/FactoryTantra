# V4.0 Test Report

Only tests that were **actually executed** are reported as passed. Environment: Linux (Ubuntu 24), Python 3.12, PostgreSQL 16, Node 22, Chromium via Playwright. No Windows, no Android SDK/device, no Tailscale.

## Summary
| Suite | Result |
|---|---|
| Backend (pytest, real PostgreSQL) | **479 passed, 2 skipped, 0 failed** (481 collected) |
| Desktop unit (Vitest) | **15 passed** |
| Desktop end-to-end (real Chromium, live server) | **18 passed, 0 failed** |
| Service runner (real processes) | 9 passed (included in the backend count) |
| V3.1 -> V4.0 upgrade on a database built by the unmodified V3.1 code | passed: 62 tables / 373 rows identical |
| Downgrade 0017 -> 0016 -> upgrade on a populated database | passed: 62 tables / 768 rows identical |
| Backup -> verify -> restore into an empty database | passed: 62 tables / 768 rows identical (content hashes) |
| Android (`flutter analyze`, `flutter test`, build) | **NOT RUN** (no Flutter SDK); 14 Dart tests written |
| PowerShell scripts, Task Scheduler start-up, reboot, service recovery on Windows | **NOT RUN** |
| Tailscale connectivity / Serve / owner connecting remotely | **NOT RUN** |

Baseline before changes (V3.1 as supplied): 402 passed, 1 failed (missing `xlwt` module in the sandbox, installed afterwards, then passing), 2 skipped = 405 collected.
V4.0 added 75 backend tests: developer 25, employees/migration 11, drawing library 14, desktop/help 16, service runner 9. Tests changed deliberately because V4.0 changes a V3.1 rule: role count (3 -> 4), server version, schema head, and the browser-console role gate (replaced by an "account without permissions is refused" test + an "employees can sign in" test).
Skipped (pre-existing): `test_console_e2e` (needs jsdom under tests/e2e), a drawing-permission test that cannot run as root.

## What the V4.0 backend tests cover
Developer role and permissions (owner/admin get none; developer gets no business data); health/versions/errors/routes/probe (GET-only, as the caller, no self-probing, no traversal)/database/network (never claims Tailscale without the client)/diagnostics; confirmation words, reasons, audit rows and redaction for backup and restart; owner/developer exclusions (XP, assignment, preferences); employee lifecycle (sessions revoked, archive only after deactivation, delete only without history with explanation, last owner, no silent conversion); developer password rules; migration 0017 round trip and timestamp back-fill; folder browser (approved roots only, symlink escape, traversal), aliases (CRUD, no chains, audited), hierarchy matching (company/product/variant narrowing, other-company folder never unique, nothing auto-linked when uncertain), scan statistics; desktop hosting (CSP, SPA fallback, traversal, no secrets in the bundle), browser sign-in for all roles, logout CSRF, Tailscale-style access without login gets 401; Help API role filtering, search, id validation, content integrity (every screen's guide and walkthrough exists); service runner (single instance, port protection, PostgreSQL arriving late, give-up timeout, READY, crash/hang/Developer-restart recovery, clean shutdown, SIGTERM, state file, logs).

## Desktop end-to-end scenarios (18)
Wrong password message; redirect when signed out; cookie HttpOnly + SameSite=Strict, no token in web storage, reload keeps session, sign-out really ends it; owner dashboard and navigation; admin navigation (no finance/audit/developer) and order detail; employee navigation and refused pages; developer landing and technical-only navigation; developer tabs (probe as self gets 403 on business data, database, network, versions, errors); typed-confirmation dialog and refused restart; Excel import (error row blocks commit, reject, corrected file commits, re-import adds nothing); Drawing Vault (browse approved root, register, scan, status cards, unmatched, alias); employee create/deactivate/archive/delete/blocked-delete/reactivate; Help Centre (contextual Help, error-message search, role filtering, walkthrough replay); tutorial dismissal; employee My Work and problem report; theme toggle and responsive menu; API error state with request ID; **cross-client** (an employee claims/starts/updates on the desktop -> visible through the phone-style API with Android headers; a phone-side update -> visible on the desktop; the Android version appears in Developer > Versions). Bugs found by these tests and fixed: logout did not end the server session (missing CSRF header), unlabeled form fields, crashing link buttons and order detail, wrong Excel wording, wrong XP/achievement/task field mapping, tasks in "assigned" status had no Start button and were missing from the board.

## Acceptance criteria status
| Criterion | Status |
|---|---|
| Existing V3.1 features remain functional | V3.1 suite passes (changed tests listed above); real V3.1 database upgraded and served |
| Owner task preferences removed | done, tested |
| Employee deactivate/reactivate/delete/archive | done, tested |
| PDFs indexed from a registered local root; aliases and approval | done, tested (Linux paths) |
| Desktop application works through FastAPI; same app locally and remotely | done, tested locally; remote over Tailscale not tested |
| Excel imports from the factory computer | done, tested in a browser |
| Android remains fully functional | **unverified** (V3.1 code unchanged except small, uncompiled edits) |
| Developer Mode on Android and desktop | desktop done; Android written, unverified |
| Windows starts Factory Tantra at boot; recovery and monitoring | supervisor tested; Windows boot/service **not tested** |
| Help Centre integrated; four guides | done (Android screens unverified) |
| Documentation consolidated | done |
| Installation instructions tested | **partly**: backend install from the packaged ZIP smoke-tested on Linux; Windows steps not |
| No mock implementations presented as finished | the app shows only real data; unverified parts are labelled |
