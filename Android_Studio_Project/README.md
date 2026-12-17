# Factory Tantra - Android app (Flutter) V2.1

Mobile app for the Factory Tantra server (owner, admin, employee). The app talks only to YOUR factory server over the factory
Wi-Fi or your VPN. No cloud.

## 1. One-time setup
1. Install Android Studio and the Flutter SDK (see `03_Android_Installation_Guide` in the documentation ZIP).
2. In this folder run `tool/bootstrap.ps1` (Windows PowerShell: `powershell -ExecutionPolicy Bypass -File .\tool\bootstrap.ps1`)
   or `tool/bootstrap.sh` (macOS / Linux). It generates the `android/` folder for your Flutter version, adds the INTERNET and CAMERA
   permissions, allows plain `http://` for the factory LAN, names the app "Factory Tantra" and runs `flutter pub get`.
3. **Check the code first:** `flutter analyze` and `flutter test`.
   The screens added or changed for V2.1 were written without a Flutter compiler and have **never been compiled**; expect a few small
   messages to fix (renamed API, missing import). The first app version compiled cleanly on the owner's machine; the pure-Dart core
   (`lib/core`) was analysed and exercised against a live server (`tool/verify_core.dart` 41 checks, `tool/verify_v21.dart` 47 checks).

## 2. Configure the server address
On first launch the app asks for the server address, e.g. `http://192.168.1.20:8000` (the factory computer's LAN address) or the VPN address.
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
