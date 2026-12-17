# Changelog - app 3.0.0+30

**Added (UNVERIFIED - not compiled; run `flutter analyze` first):**
- `lib/features/workspace/workspace_home_screen.dart`: **Work** tab for floor employees - workspace switcher, job cards with AVAILABLE NOW / RECEIVED / DONE / REJECTED / REQUIRED, claim, open drawing, reuses the existing `TaskCard` for updates (offline queue unchanged).
- `lib/features/orders/vault_drawing_viewer.dart`: PDF drawing viewer for the Drawing Vault (zoom, rotate, page navigation, thumbnails, text search) with clear messages: no drawing linked / file missing on the server / changed - not approved.
- `lib/features/orders/drawing_viewer_screen.dart`: `openComponentDrawings` tries the vault first, falls back to the older attachment viewer.
- `lib/features/home/home_shell.dart`: Work tab for employees (not owners / managers).

**Added (tested):** `lib/core/v3/v3_models.dart`, `v3_api.dart`; `test/v3_core_test.dart` (15 tests against `test/fixtures/v3_server_samples.json`, captured from the real V3 server).

**No new packages.** Version `3.0.0+30`.

**Not in the app yet:** vault administration, storage, finance and the new owner analytics screens (use the desktop console).
