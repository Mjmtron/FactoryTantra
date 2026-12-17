# Changelog (Android app)
## 4.3.0 (2026-12) - employee app redesign, undo, claims, search  (NOT COMPILED: run `flutter analyze` first)
- Employee shell is now four tabs: **My Work** (tasks grouped by priority, "Do this next", find an order or part), **Upcoming** (reserve a whole order for your stage), **Team** (directory by department), **Me** (performance, history, achievements, preferences). New files in `lib/features/employee/`.
- Task lists sort by priority (1 Urgent .. 4 Low) first, deadline second (`sortByPriority` in `lib/ui/theme.dart`); the new-order dialog offers Low and defaults to it.
- Saving a production update shows an **UNDO** bar for the server's undo window (60 s): `showUndoBar` in `progress_sheet.dart`, `SubmitResult.undoLogId`.
- Order screen: search box that filters the parts of that order on the server (`orderOverview(..., q:)`).
- Orders tab removed; "Create or change orders" is a button inside the Board (orders.write only). The server enforces order edits regardless.
- `AppUser.participatesInProduction`: admins/owners/developers who also work on the floor get My Work and Upcoming tabs.
- Version 4.3.0+43. Requires server 4.3.0.

## 4.0.0+40
Developer Mode (Developer Console as Home for developer accounts), Help Centre with walkthroughs and contextual Help, "Check server status" on the sign-in screen, app version reported to the server, developer/owner accounts without XP screens. **The V4.0 code has not been compiled or run** (see README, STATUS). Earlier history: see the project documentation's CHANGELOG.
