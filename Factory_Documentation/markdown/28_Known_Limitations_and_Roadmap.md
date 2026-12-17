# Known Limitations

## Not built / partial (honest list)
- **App screens missing for server features:** bulk editor (server API done), process-template editor, sheet-size / material-grade / thickness configuration screens,
  consumption and other new report screens (reports are available as API / export), rework list screen, employee performance screen beyond the profile page,
  component creation by hand (use Excel import or the API; templates are picked in the Excel screen).
- **iOS app never built** (`31_iOS_App_with_Codemagic`): `codemagic.yaml` and `tool/ci_patch.py` are unrun against a real Codemagic build; plugin behaviour on iOS is untested; Apple Developer membership is required.
- **Flutter UI unverified** (see `26_Testing_Report`). Plan one session of `flutter analyze` fixes.
- **Attendance and shifts** (optional module) not built; availability is set manually.
- **DWG / DXF** are stored and downloadable but not previewed; export to PDF.
- Failed offline entries cannot be retried automatically; they are kept as Failed with the server's reason.
- Reservation estimates sheets at 75% nesting yield, not real nesting.
- Order dashboard "material shortage" uses that estimate.
- Auto-assign does not model shifts, leave calendars or skill levels beyond job title / department.
- Excel: one order per file; `.xls` supported through `xlrd` (tested with a generated file only); first sheet of a workbook is read.
- Component revision history is not protected by database triggers (only the four ledgers are); it is written only by the application.
- Cancelling a component that already has production is allowed (production history is kept; unstarted steps are cancelled).
- No push notifications when the app is closed; single server process; no HTTPS out of the box (use Caddy / VPN, see the Remote Access guide).

## Suggested next steps
1. `flutter analyze` / `flutter test` / build the APK; pilot with one department on 2-3 phones.
2. Set `std_minutes_per_piece` per process; link job titles to stages; try Excel revision round-trips on real files.
3. Build the missing screens above; add attendance / shifts if wanted.
4. HTTPS (Caddy) and WireGuard; nightly off-machine backup copy.
