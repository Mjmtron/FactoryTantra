# V4.0 Implementation Report

Release report for Factory Tantra V4.0 (upgrade of V3.1). Numbers come from commands that were actually run; see the [Test Report](Factory_Tantra_V4.0_Documentation.zip: 08_Reports/V4_0_Test_Report.md) and [Known Limitations](Factory_Tantra_V4.0_Documentation.zip: 08_Reports/Known_Limitations.md) for what was not.

## 1. Implemented features
| Area | Result |
|---|---|
| Developer role + Developer APIs | Done and tested (25 backend tests). Distinct role, `dev.*` permissions only, owner/admin do not get them automatically, no finance/order access |
| Developer Console (desktop) | Done; 7 tabs; browser-tested with a developer account |
| Developer Console (Android) | **Written, never compiled** (no Flutter SDK available) |
| Owner profile: no task preferences | Done and tested (422 on change, `applicable:false`, excluded from assignment/XP/performance) |
| Employee deactivate / reactivate / archive / delete | Done and tested (11 backend tests, browser-tested) |
| Drawing Vault local-folder integration | Done and tested on Linux paths: browser inside approved roots, recursive scan (V3.1), aliases, hierarchy matching and approval, status, unmatched list (14 tests + browser test). Windows drive paths not tested |
| Desktop application | Done: 19 required sections + Developer; 11 interactive screens, 8 read-only tables; 18 browser scenarios + 15 unit tests |
| Tailscale | Application side tested (Secure cookie behind a proxy header; Developer Network tab parses the Tailscale client output with a simulated client). **Tailscale itself and Serve were not run**; guide written |
| Windows automatic start-up | Supervisor tested with real processes (9 tests); **PowerShell scripts, service account, Task Scheduler, firewall, power: written, not executed** |
| Help Centre | Done: 36 guides, 8 walkthroughs, role filtering, search, contextual help on desktop; Android screens written, not compiled |
| Documentation consolidation | Done (below) |
| Security items | Hash/revocation/CSRF/redaction/audit/rate limits as in V3.1 plus V4.0 additions; no SQL console, no path exposure, no secrets in the bundle (tested) |

## 2. Modified backend modules
`app/main.py` (request IDs, client-version tracking, 5xx capture, task state marks, install-version record, `/desktop` hosting + CSP, routers), `app/api/developer.py` (new), `app/api/help.py` (new), `app/api/users.py` (status filter, archive/unarchive, deletion-check, last-owner guard, developer password rule), `app/api/employees.py` (owner/developer preference lock), `app/api/auth.py` (browser gate, developer password on change, archive fields), `app/api/drawings.py` (browse, aliases, library status/names/unmatched), `app/api/insights.py` (version), `app/services/devtools.py` (new: redaction, error capture, metrics, DB inspector, Tailscale), `app/services/drawing_library.py` (new), `app/services/drawings.py` (hierarchy-aware matching, scan summary), `app/services/assignment.py` and ~12 services/APIs (owner/developer exclusion via `NON_FLOOR_ROLES`), `app/core/permissions.py`, `bootstrap.py`, `config.py`, `version.py`, models `auth`, `drawings`, `system`.

## 3. Modified Android modules (unverified)
New: `lib/features/developer/developer_screen.dart`, `lib/features/help/{help_screen,tutorial_banner}.dart`, `lib/core/v4/{roles,format,help_models}.dart`, `lib/core/app_info.dart`, `test/v4_core_test.dart` (14 tests) + `test/fixtures/v4_server_samples.json` (captured from the real V4.0 server). Changed: `home_shell.dart` (developer-only Home, contextual Help button, first-time banner), `more_menu.dart`, `login_screen.dart` (Check server status), `app_state.dart` (`publicStatus`), `api_client.dart` (client version headers), `system_health_screen.dart`, `pubspec.yaml` (4.0.0+40), README.

## 4. New desktop modules
`src/lib` (api, auth, nav, hooks, utils), `src/components` (ui kit, Layout, DataTable, AutoTable, Markdown, Page/Help/Tutorial), `src/pages` (Login, Dashboard, Orders+detail+DrawingReview, ExcelImport, Employees, DrawingVault, Developer, MyWork, Help, Settings, Lists), tests, e2e.

## 5. Database migration
0017 (additive): `error_events`, `drawing_aliases`, `users.deactivated_at`, `users.archived_at` (existing inactive users get `deactivated_at`). Round trip tested; real V3.1 -> V4.0 upgrade verified: **62 tables / 373 rows identical** (content hashes), V4.0 server then ran on that database.

## 6. Windows start-up configuration
Task `FactoryTantraServer` at start-up (30 s delay) as dedicated account `FactoryTantraSvc` (batch-logon only), running `scripts/service_runner.py`; nightly backup task; firewall limited to Tailscale range + local subnet; PostgreSQL/Tailscale services set to automatic and self-restarting; optional power settings. See [Windows Service Management](see the Documentation ZIP) (includes the manual test list; **not executed on Windows**).

## 7. Tailscale configuration
Option A plain tailnet address with firewall; Option B Tailscale Serve (`tailscale serve --bg --https=443 http://127.0.0.1:8000`), never Funnel; `WEB_REQUIRE_HTTPS`. Tailscale connectivity is not authorisation (tested). See [Tailscale Networking](see the Documentation ZIP).

## 8. Documentation consolidation
V3.1 set: **207 files** (72 Markdown guides, about 120 DOCX/PDF/PNG duplicates and images, per-version changelogs). V4.0 set: **one Markdown tree of 45 files** in the required structure. Merged: the Excel/orders/bending/order-flow guides into *Orders and Excel Import* and *Production Workflow*; inventory/material/consumption into *Inventory and Materials*; drawing vault/PDF indexing/revision/folder setup into *Drawing Vault*; five role-specific manuals into four generated role guides; backup/security/troubleshooting/deployment/update/rollback into the Maintenance and Technical sections; developer notes and feature-modification recipes into Coding Standards (appendices); manual SQL into Database and Migrations (appendix); six changelogs into one. Removed: DOCX/PDF duplicates, stale diagrams (architecture/ER images predate the desktop app), version-specific upgrade guides, contradictory version labels (V2.1-V3.1 references scrubbed from carried-over text). The in-app Help library is the single source for the role guides. Reference documents are generated from the code. Not carried over (obsolete or superseded): iOS/Codemagic notes remain in the Android project README; the V2.x-era upgrade rehearsals.

## 9. Test results
See [Test Report](Factory_Tantra_V4.0_Documentation.zip: 08_Reports/V4_0_Test_Report.md): backend **479 passed, 2 skipped, 0 failed (481)**; desktop unit **15/15**; browser end-to-end **18/18**; service runner 9/9 (inside the backend count); real data upgrade, backup/restore round trips passed. Android and Windows: not run.

## 10. Known limitations
See [Known Limitations](Factory_Tantra_V4.0_Documentation.zip: 08_Reports/Known_Limitations.md).

## 11. Installation and upgrade instructions
New install: [Installation Guide (Windows)](see the Documentation ZIP) then [First-Time Setup](see the Documentation ZIP). Upgrade from V3.1: [Update and Upgrade](see the Documentation ZIP) (back up first; schema 0016 -> 0017; nothing is deleted).
