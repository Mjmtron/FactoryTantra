
# Factory Tantra V3.0 - Start Here

Factory Tantra is a self-hosted factory management system for a sheet-metal / laser-cutting factory: a **server** (FastAPI +
PostgreSQL) on the factory computer is the single source of truth; a **mobile app** (Flutter, Android) is used by the owner,
administrators and employees; V3 adds a **desktop Owner Console** in the browser. No cloud service, no subscription.

## New in V3.0 - read guides 42-60
42 overview and architecture - 43 Worker Mode - 44 CAD - 45 Laser - 46 Bender - 47 Buffer - 48 Packager / Transporter - 49 Admin guide -
50 Owner mobile - 51 **Owner desktop console** - 52 **Remote access** - 53 **Drawing Vault** - 54 PDF indexing - 55 drawing revisions -
56 **Dynamic workflow** - 57 **Storage Guardian** - 58 clean-up policies - 59 **upgrade V2.3 -> V3 (do the rehearsal first)** - 60 install notes.

## The deliverables
| File | Contents |
|---|---|
| `Factory_Tantra_V3_Server.zip` | server source, 14 Alembic migrations, scripts, 299 tests |
| `Factory_Tantra_V3_Android_Studio.zip` | Flutter project (`lib/`, `test/`, `tool/`) |
| `Factory_Tantra_V3_Documentation.zip` | this manual (Markdown, PDF, DOCX, diagrams) |
| `Factory_Tantra_V3_Remote_Owner_Access.zip` | Owner Console copy, HTTPS proxy configs, VPN guide, Windows scripts, checker |
| `Factory_Tantra_V3_Continuation.md` | for continuing development in a new AI conversation (not inside a ZIP) |

## READ THIS: what was verified and what was not
**Verified by running:** 299 server tests on PostgreSQL 16 (233 inherited + 66 new); migrations 0011-0014 up and down with data kept;
a V2.3-state database rehearsed through the upgrade on a copy; real backup -> verify -> mirror -> restore-test; the Owner Console
(24-27 browser checks in a simulated browser, also **through a real HTTPS reverse proxy**); the proxy configs; 15 Dart model tests on real server
JSON; Dart analysis of `lib/core`; performance figures (guide 54, 26).
**NOT verified:** the Flutter UI was **never compiled** (no Flutter SDK reachable): the new Work tab, the vault viewer and the edits to two existing
files are unverified until you run `flutter analyze` / `flutter test` / `flutter build apk`. Also not run: the Windows PowerShell scripts (parse-checked only), real phones, real
factory Wi-Fi / VPN, a real browser (jsdom only), OCR (not built).

## Order of work
1. Server: guide 04 (and 59 if upgrading). 2. Owner account. 3. `http://<server-ip>:8000/owner-console/`. 4. App: guide 03.
5. Drawings: guide 53. 6. Remote access: guide 52. 7. Backups: guide 17 + 57.

## Guide index
See the file list; every guide has the same name in `markdown/`, `pdf/` and `docx/`. The API reference (21) and the ER diagram are generated from the code.
