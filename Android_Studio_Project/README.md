# Factory Tantra - Android app (Flutter) V4.0

Mobile app for the Factory Tantra server (owner, admin, employee, **developer**). The app talks only to YOUR factory server over the factory
Wi-Fi or over Tailscale. No cloud. One app for every role: the screens you see come from the permissions of your account.

## What is new in V4.0
- **Developer Mode** (accounts with the new *developer* role): the Developer Console is the Home screen - Overview with emergency
  diagnostics, Error Centre, API Explorer (GET only), Database (read-only), Network (Tailscale), Maintenance (health/integrity checks,
  backup, restart, service log, drawing scanner), Versions. It uses the same `/dev/*` server APIs and the same permissions as the desktop
  Developer Console; the server decides what each account may do. Dangerous actions need a reason and a typed word and are audited.
- **Help Centre** (menu > Help, and the Help button on every tab): the same shared guide library as the desktop app, filtered for your role,
  with search and first-time walkthroughs (dismissible banner, replay from Help).
- **Check server status** on the sign-in screen: works without signing in (`/status`) so a developer can tell "server off / Tailscale down" from
  "PostgreSQL unavailable".
- The app now reports its version to the server (Developer > Versions lists the app versions in use).
- Owners and developers have no XP/task screens; developer accounts see no production screens.
- Everything from V3.1 is unchanged (offline queue and sync, task boards, scanning, drawings, inventory, XP, reports).

## STATUS: read this before building
The V4.0 additions (`lib/features/developer`, `lib/features/help`, `lib/core/v4`, changes in `home_shell.dart`, `more_menu.dart`,
`login_screen.dart`, `app_state.dart`, `api_client.dart`) were written **without a Flutter SDK or Android device in the build environment**:
they have **never been compiled, analysed or run**. The pure-Dart logic has unit tests (`test/v4_core_test.dart`) that read JSON captured from the
real V4.0 server (`test/fixtures/v4_server_samples.json`) - but those tests have not been run either. Run `flutter analyze` and `flutter test`
first and expect a few small messages (a renamed API, an unused import). The V3.1 code base compiled on the owner's machine.

## 1. One-time setup
1. Install Android Studio and the Flutter SDK (see `03_Android_Installation_Guide` in the documentation ZIP).
2. In this folder run `tool/bootstrap.ps1` (Windows PowerShell: `powershell -ExecutionPolicy Bypass -File .\tool\bootstrap.ps1`)
   or `tool/bootstrap.sh` (macOS / Linux). It generates the `android/` folder for your Flutter version, adds the INTERNET and CAMERA
   permissions, allows plain `http://` for the factory LAN, names the app "Factory Tantra" and runs `flutter pub get`.
3. **Check the code first:** `flutter analyze` and `flutter test`.
   The V4.0 screens (see STATUS above) have never been compiled; expect a few small
   messages to fix (renamed API, missing import). The first app version compiled cleanly on the owner's machine; the pure-Dart core
   (`lib/core`) was analysed and exercised against a live server (`tool/verify_core.dart` 41 checks, `tool/verify_v21.dart` 47 checks).

## 2. Configure the server address
On first launch the app asks for the server address, e.g. the server's Tailscale name or IP with `:8000` (`http://<tailscale-name>:8000`), or `https://<name>.ts.net` when the server uses Tailscale Serve, or the LAN address at the factory.
It is stored on the phone; change it from the sign-in screen. Use `http://<ip>:8000/health` in the phone's browser to test it.
For HTTPS (recommended on VPN / internet) remove `usesCleartextTraffic` from the manifest after putting the server behind HTTPS.

## 3. Build and install
```
flutter run                         # phone connected by USB, debugging on
flutter build apk --release         # build/app/outputs/flutter-apk/app-release.apk
```
Copy the APK to each phone and install it (allow "install unknown apps").

## 3b. iPhone (optional)
See `31_iOS_App_with_Codemagic` in the documentation ZIP. In short: push this folder to a private GitHub repository, connect it to Codemagic, run the `check-and-android`
workflow in `codemagic.yaml` first (compiles, analyses, tests, builds an APK - no Apple account), then `ios-testflight` once you have an Apple Developer membership and an
App Store Connect API key. **Never run yet** - expect to fix small things on the first iOS build. `tool/ci_prepare.sh` and `tool/ci_patch.py` generate and configure `android/` and `ios/` in CI.

## 4. Roles
Exactly three: **owner**, **admin**, **employee**. The tabs a person sees come from the permissions the server gives their role.

## 5. Structure
`lib/core` pure Dart (API client, models, forms, offline queue, sync engine, Excel decision logic) - no Flutter imports.
`lib/data` http, SQLite, secure storage, WebSocket, draft store. `lib/state` app state. `lib/features/*` screens. `lib/ui` theme + widgets.
`test/` unit tests (flutter_test). `tool/` bootstrap scripts and live harnesses.

## 6. Live checks against a running server (optional)
With the server running on freshly seeded demo data and an owner (`owner` / `Owner@12345`, see `23_Developer_Notes`):
`dart run tool/verify_core.dart http://SERVER:8000` and `dart run tool/verify_v21.dart http://SERVER:8000`.

## 7. Features by role
Employee: personal dashboard, my tasks, **available tasks (claim)**, production updates (offline-safe), history, notifications, my profile and availability, scan component QR.
Admin: everything operational - orders and structure, Excel sync (preview / approve), stock (sheets, issue), team, task assignment, reports, settings.
Owner: all of the above plus System health, permissions, audit.

## V2.3 additions (Adaptive Workforce Intelligence)
New code: `lib/core/v23/` (`v23_api.dart` typed server calls, `awi_rules.dart` validation shared with the server's rules) and `lib/features/awi/` (My XP, My entries / corrections, Skills, Performance, Achievements + leaderboards, Corrections & flags, Factory intelligence, XP settings; all reachable from the More menu).
Tests / checks: `flutter test` (includes `test/v23_core_test.dart`), `dart analyze lib/core tool`, and the live harness
`dart run tool/verify_v23.dart http://SERVER:8000` (needs a freshly seeded server: `python -m seed.sample_data`; owner `owner` / `Owner@12345`).
**Verified:** the Dart core and harnesses (type-checked and run against a V2.3 server: 39 + 41 + 47 checks). **Not verified:** the 8 new screens were written without a Flutter SDK (syntax-checked only) - run `flutter analyze` and fix any small issues first.
