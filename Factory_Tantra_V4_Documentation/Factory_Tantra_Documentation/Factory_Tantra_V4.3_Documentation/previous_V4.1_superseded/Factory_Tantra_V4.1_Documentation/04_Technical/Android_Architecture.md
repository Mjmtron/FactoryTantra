# Android Architecture

The Flutter app is **one app for every role**; there is no separate developer app. Project: `Factory_Tantra_V4.0_Android.zip` (Android Studio / Flutter, `pubspec.yaml` 4.0.0+40).

> **Status.** The V3.1 code base compiled and ran on the owner's machine. The **V4.0 additions were written without a Flutter SDK or device and have never been compiled, analysed or run** (the build environment could not download the Flutter toolchain). Treat them as unverified source until `flutter analyze` and `flutter test` have passed on your machine; expect a few small fixes. The pure-Dart logic has unit tests that read JSON captured from the real V4.0 server, but those tests have not been run either.

## Layers
| Layer | Where | Role |
|---|---|---|
| State | `lib/state/app_state.dart` (provider `ChangeNotifier`) | signed-in user + permissions, connectivity, unread count, realtime events, offline queue counters |
| Network | `lib/core/network` (`ApiClient`, `TokenStore`, `HttpTransport`) | bearer token, **one shared refresh on 401**, error mapping; sends `X-Client-Platform: android` and `X-Client-Version: 4.0.0` on every call |
| Offline | `lib/core/sync` (`LocalStore` SQLite, `SyncEngine`, `QueuedOp`) | production updates are queued on the phone and sent with an idempotency key; conflicts are shown with a reason |
| Realtime | WebSocket (`RealtimeService`) | the server pushes changes; screens reload |
| API helpers | `lib/core/v21 v23 v3 v31` | typed calls per release |
| UI | `lib/features/*`, `lib/ui` | screens, shared widgets (`SectionCard`, `AsyncView`, `Field`, `runGuarded`), dark industrial/game-style theme |
| V4.0 logic | `lib/core/v4` (`roles.dart`, `format.dart`, `help_models.dart`) | Flutter-free, unit-tested |

## Roles and navigation
Bottom navigation is built from **permissions**, never role names (`home_shell.dart`). V4.0: a **developer-only** account (technical permissions, none of `dashboard.owner`, `tasks.assign`, `production.update_own`, `orders.read`) gets the Developer Console as Home plus Alerts, and no production, XP, leaderboard or scan screens. An account that holds developer permissions *and* business permissions keeps its normal tabs and opens the console from the menu. Owners and developers have no XP/task screens (the server excludes them from XP and assignment).

## Developer Mode (`lib/features/developer/developer_screen.dart`)
Seven tabs, each shown only if the account holds the matching `dev.*` permission: Overview (emergency diagnostics with recommendations, CPU/RAM/disk, services, background tasks), Errors (category filter, redacted traceback), API (GET-only probe, route list), Database (read-only: size, schema, integrity, tables), Network (Tailscale state as verified by the server's Tailscale client, or *unknown*), Maintenance (health/integrity checks, service log, backup history, drawing scanner, **Trigger backup** and **Restart backend** behind a reason + typed word dialog), Versions. It calls the same `/dev/*` endpoints as the desktop console: same permissions, same server-side redaction; the app never receives server paths, environment variables or secrets and has no SQL or shell. **Check server status** on the sign-in screen calls the public `/status` endpoint to separate "server unreachable" from "PostgreSQL unavailable" when sign-in is impossible.

## Help Centre (`lib/features/help`)
`GET /help/guides` and `/help/tutorials` (the shared library also used by the desktop app, filtered by role on the server). Search, guide view with steps and related guides, replayable walkthroughs, a dismissible first-time banner per account, and a **Help** button on every tab that opens the guide for that tab (`contextHelpFor`).

## Tailscale
The app does not embed Tailscale. Install the Tailscale app on the phone, join the tailnet, and enter the server's Tailscale name/IP (`http://name:8000`) or `https://name` (Tailscale Serve) in *Server address*. See [Tailscale Networking](Tailscale_Networking.md). If cleartext `http://` is used the Android manifest must allow it (the bootstrap script patches this; prefer https with Serve).

## Build
```
tool/bootstrap.ps1        # generates android/ for your Flutter version, adds INTERNET + CAMERA permissions, allows cleartext for the LAN, runs pub get
flutter analyze
flutter test
flutter build apk --release
```
CI definition: `codemagic.yaml` (check-and-build workflow; iOS/TestFlight optional). Details: the project README.

## Tests
`test/` (V3.1 suites, plus `v4_core_test.dart`: role handling, contextual help mapping, dangerous-action confirmation, help models, developer-console data shapes against real server JSON). Integration against a live server: `tool/verify_*.dart`.

## Not verified in V4.0
Compilation of the V4.0 Dart code, widget behaviour on a device, Developer Mode on a small screen, Help Centre navigation on a device, offline queue behaviour with the V4.0 server, cross-device sync (phone <-> desktop), Tailscale connectivity from a phone.

---
## V4.1 changes (Android)
New: `lib/features/worker/team_sheet.dart` (participants, activity, share), `v21_api.dart` calls (`taskParticipants`, `taskLogs`, `taskColleagues`, `shareTask`), `available_tasks_screen.dart` (Join / Take, "N working"), a TEAM button on `task_card.dart`, version 4.1.0. The app keeps using plain JSON maps, so the added server fields (`shared`, `participants`) are optional. **Not compiled or run by the author (no Flutter SDK).** The server stays compatible with older app builds.
