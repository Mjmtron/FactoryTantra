# Windows server installation and Android Studio setup - V3 notes

The base procedures are unchanged: guide **04** (server, including `start_server.bat`) and guide **03** (Android Studio, `tool/bootstrap`).

**Server:** Python 3.12, PostgreSQL 16 (listen on localhost only), then `start_server.bat`. V3 needs no new Python package (PyMuPDF was
already required). Back up, then upgrade as in guide 59. Optional: set `BACKUP_SECONDARY_DIR`, register drawing folders, set up HTTPS
(guide 52). Schedule `scripts\backup.ps1` nightly with Task Scheduler: V3 verifies each backup and copies it to the second location.

**Android Studio:** run `tool/bootstrap` (creates `android/`), then in this order: `flutter pub get`, `flutter analyze`, `flutter test`,
`flutter build apk`. V3 added no packages to `pubspec.yaml`. **These commands could not be run where V3 was written**, so expect to fix a few
small analyzer messages in the new files: `lib/features/workspace/workspace_home_screen.dart`,
`lib/features/orders/vault_drawing_viewer.dart`, and the edits to `drawing_viewer_screen.dart` and `home_shell.dart`.
The new pure-Dart models (`lib/core/v3`) are tested (15 tests against real server JSON) and analyze with no issues.
