# Factory Tantra - Mobile App (Flutter)

Mobile client for the Factory Tantra server: worker task cards with XP/levels, bulk production entry, owner dashboard,
orders, inventory, team/machines, notifications, reports. Works offline for production entries and syncs automatically.

> **Status you should know:** the build environment for this delivery could not run the Flutter compiler. All files parse and
> imports resolve; the non-UI core (`lib/core`) is analysed clean and verified live against the server, but the **UI has not been
> compiled or run**. Expect a short fix-up on first `flutter analyze`. See the documentation package (`00_START_HERE`).

## First build
1. Install Android Studio + Flutter (see `01_Installation_Guide_Android_Studio`).
2. In this folder run `tool/bootstrap.sh` (Linux/macOS) or `tool/bootstrap.ps1` (Windows). It generates `android/` for your Flutter
   version, allows network/cleartext LAN traffic, names the app "Factory Tantra", and runs `flutter pub get`.
3. `flutter analyze` and `flutter test`.
4. Connect a phone and `flutter run`, or `flutter build apk --release` ->
   `build/app/outputs/flutter-apk/app-release.apk`.
5. First screen: enter the server address (e.g. `192.168.1.50:8000`), sign in.

## Structure
```
lib/core/    pure Dart (no Flutter): network client + token refresh, models, offline queue & sync engine, maths
lib/data/    platform pieces: package:http transport, SQLite queue/cache, secure token storage, WebSocket
lib/state/   AppState: session, connectivity heartbeat, realtime ticks, automatic sync
lib/features/ screens by area (auth, worker, owner, orders, inventory, team, alerts, reports, settings, home)
lib/ui/      theme (dark industrial, amber/teal) and shared widgets
test/        flutter_test unit tests (not run by the author)
tool/        bootstrap scripts, verify_core.dart (live check against a server)
```
Nothing about the factory is hard-coded: the server address is entered in the app; stages, materials, departments, machines and
roles all come from the server.

## Verify the core against a live server (no Flutter needed)
```bash
dart run tool/verify_core.dart http://SERVER:8000     # needs demo data: python -m seed.sample_data on the server
```
33 checks: login, parsing, offline queue, lost-response replays (no double counting), conflicts, atomic bulk, token refresh.

## Notes
- Android only has been targeted (iOS code is portable but never built).
- Inventory and order edits require a live connection by design; only production entries are queued offline.
- For HTTPS, remove `android:usesCleartextTraffic="true"` from the manifest after switching the server to `https://`.
