# Factory Tantra V4.3 - continuation notes

**State:** V4.3 is built on your V4.1 upload. Backend and desktop are tested; the Android app and the Windows scripts were never run. Read `CHANGELOG_and_Test_Report_V4.3.md` first (it lists, item by item, what is verified).

## Open decisions (need the owner)
1. Priority levels: the system has four (1 Urgent .. 4 Low); the brief said three. Kept four, default 4.
2. Block sheet writes on `/inventory` once every phone runs 4.3 (today they are still accepted for old apps).
3. Whether the desktop needs Team directory, order claiming, Undo and in-order search (all exist on the server; see parity matrix section 4).

## Next work, in order
1. `flutter pub get && flutter analyze && flutter test`; fix whatever the compiler finds in `lib/features/employee/*`, `home_shell.dart`, `order_stage_screen.dart`, `progress_sheet.dart`.
2. Windows test list (`Windows_Server_Guide.md` section 18); fix scripts as needed.
3. Desktop gaps above; a browser walk-through of Employees > Edit, Job Titles, Notifications > Send.
4. Profile pictures (no storage exists), certificate pinning (S-12), a person-led penetration test.

## How to work on it
- Server: `cd Factory_Server`, create a test DB, `python -m pytest tests -q` (about 8 minutes; run in chunks if your tool has a time limit; tests write into `storage\` - delete the generated files before packaging).
- Desktop: `npm install --legacy-peer-deps`, `npm run build`, copy `dist\*` into `Factory_Server\app\web\desktop\`.
- Conventions kept: server is the source of truth; permissions are enforced by the backend; ledgers (production logs, XP, audit) are append-only; additive migrations only; tests for every business rule; report untested things as untested.
