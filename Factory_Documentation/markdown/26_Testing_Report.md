# Testing Report - V3.0

Everything below was **actually executed** in the build sandbox (Ubuntu, PostgreSQL 16, Node 22 + jsdom 24, Dart SDK 3.14.1 without Flutter,
Caddy 2.8.4, PowerShell 7.4.6). Nothing was run on Windows, on a phone, or with the Flutter SDK.

## Server - 299 tests passed (PostgreSQL 16, real database)
233 inherited from V2.3 (all still pass) + 66 new:

| File | Tests | What it proves |
|---|---:|---|
| `test_drawings.py` | 18 | folders / permissions, PDF text + metadata guess with confidence, originals untouched, unchanged files not re-read, search filters, moved file keeps identity and links, missing file -> "missing on the server" message, no-link message, unreachable folder marks nothing missing, modified file = new version needing approval, replace needs reason + history kept, unique / ambiguous / none matching and bulk link of only the certain ones, identical copies are not ambiguous, worker access rules, path escape blocked, audit, migration 0011 round trip, viewer pages / rotate / thumbnails / search / messages |
| `test_workflow_v3.py` | 9 | skip needs a reason and counts as no production, not-required and restore, next required stage becomes the dependency, production blocks skipping, partial-quantity handover view, bender only sees parts with bending, workspace access + multi-role switcher, laser jobs, migration 0012 round trip |
| `test_storage_guardian.py` | 16 | permissions, preview changes nothing, only old safe files deleted, referenced files and symbolic links skipped, cache eviction, config validation, dashboard numbers, growth from snapshots, real backup -> verify -> mirror -> **restore test**, corrupt backup refused + DB clean-up blocked, last valid backup never pruned, backup script verifies / mirrors / keeps old on failure, **upgrade rehearsal on a V2.3-state database**, DB health + VACUUM, reversible archiving, duplicate report, migration 0013 round trip |
| `test_owner_console.py` | 20 | analytics permissions, bottlenecks from real output days and "no prediction" when history is missing, delay-risk levels, capacity marked as estimate, quality by machine not person, utilisation, inventory, finance (actual vs estimate, void, audit, nothing deleted), revenue / expenses from entered data only, CSV permissions + formula guard, browser cookie flags and refresh / logout / expiry, https requirement, mobile token cannot be used in the browser path, failed-login audit without passwords, lockout, security headers, migration 0014 round trip |
| `test_console_e2e.py` | 1 | the real console page in jsdom against a live server (30+ checks, below) |
| `test_perf_v3.py` | 2 | performance figures (below) |

Two inherited tests were changed on purpose: `test_phase4` (server version 3.0.0 and migration head 0014) and `test_v22` (audit pruning is now opt-in, so the
test sets 90 days explicitly).

## Owner Console (desktop) - simulated browser (jsdom), not a real browser
* Against a live server with data (pytest): no inline scripts / handlers / styles, CSP header, login errors, employee refused, HttpOnly + SameSite=Strict cookie, every page loads, HTML in data is escaped, sort, filter, CSV download, period change, finance price / cost / void with correct arithmetic, clean-up preview, session restore from cookie, sign-out.
* **Through a real Caddy HTTPS proxy** with an empty database: 27 of 27 checks.
* Layout on a real desktop screen, real Chrome / Edge, printing: **not tested**.

## Remote access
Real Caddy 2.8.4 in front of the server with the shipped example configs: source restriction returns 403 to an address outside the list; LAN config 13 of 13 checks (headers, HSTS, clean refusal of wrong passwords, no cookie on failure, throttling to 429, analytics need sign-in); internet config 20 of 20 (everything except the console routes answers 404: `/auth/login`, `/docs`, `/openapi.json`, `/orders`, `/employees`); the proxied client address reaches the audit log. The eight PowerShell scripts were **parse-checked only**; the `.env` editor script was run under PowerShell 7 on Linux. Firewall rules, scheduled task, WireGuard and the real internet path: **not tested**.

## Migrations and backups
Round trips 0011, 0012, 0013, 0014 and down to 0010 with production data kept; rehearsal on a copy leaves the live database untouched and every row count identical; real `pg_dump` backups verified, mirrored and restored into a scratch database.

## Flutter / Dart
* 15 new Dart tests (`test/v3_core_test.dart`) run with the Dart SDK against JSON **captured from the real V3 server**: 15 / 15 (run through a small stand-in for `flutter_test`, because Flutter is not available).
* `dart analyze` on `lib/core` (including the new `lib/core/v3`): no issues. Every one of the project's Dart files parses.
* **`flutter pub get`, `flutter analyze`, `flutter test`, the Android build, the APK, navigation for each role and all new screens: NOT RUN.** The analyzer was run on the new UI files only to check that nothing from our own code was unresolved (only Flutter / provider symbols were, as expected).

## Performance (sandbox, 1 CPU - relative indicators, not factory hardware)
300 PDFs indexed in 0.94 s (3.1 ms / file); unchanged re-scan 46 ms; vault search 24 ms; page render at 2x 42 ms. Mean API response over 5 calls with a 40-component order:
overview 110 ms, bottlenecks 105, delay-risk 71, capacity 65, workspace jobs 78, storage dashboard 18, DB health 13, orders 8. Mobile start-up time, storage growth over time and clean-up impact on a busy server were **not measured**.

## Defects found by testing and fixed during V3
Move detection inside one scan created a duplicate row; two analytics queries used the wrong result API; the primary job title was read from the wrong object; the console could draw a slow response for a page you had already left; form fields were read in a way jsdom (and strict browsers) may not support; `.gitkeep` showed up as a "backup" in largest files; V2.2's weekly clean-up deleted audit rows after 90 days and could prune the last valid backup (both changed to match the V3 rules).

## NOT executed (be aware)
Flutter analyze / test / build / APK / devices; Windows scripts, firewall, Task Scheduler, WireGuard; real browsers; real phones, real Wi-Fi / VPN; OCR (not built); iOS / Codemagic; Docker; concurrency tests beyond the inherited claim tests; load tests; mobile start-up time.
