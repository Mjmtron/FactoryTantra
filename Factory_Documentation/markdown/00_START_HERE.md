# Factory Tantra - Start Here

Factory Tantra is a self-hosted factory management system: a **server** that runs on your factory computer
(the single source of truth) and a **mobile app** that owners, administrators, supervisors and workers install on
their phones. No cloud service, no subscription.

## The three ZIP files

| ZIP | What it is | Use it for |
|---|---|---|
| `Factory_Server.zip` | FastAPI + PostgreSQL backend, scripts, Docker files, tests | Install **first**, on the factory computer |
| `Android_Studio_Project.zip` | Flutter app source (app name **Factory Tantra**) | Build the APK once, install on phones |
| `Factory_Documentation.zip` | This manual | Reference |

## Order of work

1. **Extract `Factory_Server.zip`** on the factory computer and follow `02_Server_Setup_Guide`.
   Linux: `./scripts/install.sh --owner-user owner --owner-name "Your Name"`.
   Windows: `.\scripts\install.ps1 -OwnerUser owner -OwnerName "Your Name"` (see the status note below).
2. **Create the first owner account** - the installer asks for the owner password. (Manually:
   `python -m scripts.create_owner --username owner --full-name "Your Name"`.)
3. **Check the server**: open `http://<factory-computer-ip>:8000/docs` in a browser from a phone on the same Wi-Fi.
4. **Extract `Android_Studio_Project.zip`**, run `tool/bootstrap.sh` (or `tool/bootstrap.ps1`), then follow
   `01_Installation_Guide_Android_Studio` to build the APK.
5. **Install the APK on phones**, open the app, enter the server address (`http://<factory-computer-ip>:8000`),
   sign in as the owner, then create employees in the **Team** tab.
6. (Optional) Load demo data to explore: `python -m seed.sample_data` (demo password `Demo@12345` - remove before real use).
7. Configure remote access and backups: `03_Remote_Access_Guide`, `09_Backup_and_Recovery_Guide`.

## What was verified, and what was not (please read)

Honest status of this delivery. Full details are in `13_Test_and_Verification_Report`.

**Verified by actually running it**
- Server: **71 automated tests pass** against a real PostgreSQL 16 database created by the real migrations
  (authentication, permissions, inventory ledger, concurrency, workflow, production rules, offline-sync endpoints,
  WebSocket broadcasts, reports in JSON/Excel/PDF, Excel/CSV import, file upload security, deadline alerts).
- The full factory scenario (Company X -> Order 1001 -> 10 components -> reservation -> every stage by different
  workers -> inventory ledger consistency) passes end to end.
- Backup -> destroy data -> restore was run for real (database and uploaded files recovered).
- The Linux installer was run in a clean directory (virtualenv, `.env`, database, migrations, owner account,
  start/health/stop/restart).
- The app's **non-UI core** (API client, token refresh, models, offline queue and sync engine) passes Dart static
  analysis with zero issues and **33 live checks** against the running server, including offline queueing, lost
  responses that must not double-count, conflicts and token refresh.

**NOT verified - you must test these**
- **The Flutter UI and the APK build.** The build environment used to create this delivery could not install the
  Flutter SDK or Android SDK. All 42 Dart files parse correctly and imports resolve, but the UI code has **not been
  compiled**. Expect to run `flutter analyze` and possibly fix small compile errors on first build. The unit tests in
  `test/` (written with `flutter_test`) have not been run.
- Windows PowerShell scripts and `docker-compose.yml` (written carefully, not executed).
- iOS (the code is portable, never built), real phones, real factory Wi-Fi, and multiple phones at once.
- Remote access through your router/ISP (depends on your network).

Known gaps against the original specification are listed in `11_Roadmap_and_Known_Limitations`.
