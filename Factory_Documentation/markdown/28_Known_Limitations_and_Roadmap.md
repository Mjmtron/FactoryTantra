# Known Limitations

## V3.0 - not built or not verified (honest list)
**Not built:** OCR for scanned drawings; OS file-change notifications; DXF import, nesting workspace and approval, CypCut export; bend angles / sequence; defect categories, defect photographs, inspection records; label printing, packing types, missing-component screen; transporter screens and proof of delivery; revision notifications; drawing revision stored on each production entry; configurable dependencies beyond "previous required step"; employee availability in bottleneck prediction; machine-hour and electricity cost calculation (costs are entered by hand); PDF report export (CSV only); the new analytics inside the **mobile** Owner screens; Flutter screens for vault administration, storage and finance (API + desktop console only); two-factor sign-in.
**Not verified:** all new Flutter UI (never compiled); Windows scripts, firewall, Task Scheduler, WireGuard; real browsers and phones; the internet path; the old V2.3 app against the V3 server.
**Behaviour to know:** handover is strict by default (switch a process to piecewise in guide 56); departments need 3 days of recorded output before the console predicts; the Owner Console's capacity and risk figures are estimates; a changed PDF is never swapped in automatically; skipping a step is refused once production exists on it.
**Next steps (suggested order):** compile and fix the Flutter code; run the Windows scripts on a test PC; build the nesting / approval objects for CAD and laser; inspection + defect categories; revision notifications; mobile Owner analytics screens.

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
- Auto-assign does not model shifts or leave calendars. (V2.3 adds skill requirements per process.)
- Excel: one order per file; `.xls` supported through `xlrd` (tested with a generated file only); first sheet of a workbook is read.
- Component revision history is not protected by database triggers (only the four ledgers are); it is written only by the application.
- Cancelling a component that already has production is allowed (production history is kept; unstarted steps are cancelled).
- No push notifications when the app is closed; single server process; no HTTPS out of the box (use Caddy / VPN, see the Remote Access guide).

## Suggested next steps
1. `flutter analyze` / `flutter test` / build the APK; pilot with one department on 2-3 phones.
2. Set `std_minutes_per_piece` per process; link job titles to stages; try Excel revision round-trips on real files.
3. Build the missing screens above; add attendance / shifts if wanted.
4. HTTPS (Caddy) and WireGuard; nightly off-machine backup copy.


## V2.2 notes
* Messages sent before V2.2 cannot be edited or unsent (they carry no message id); new messages can.
* The weekly clean-up deletes audit rows older than 90 days by default (change `RETENTION_AUDIT_DAYS`, 0 = keep forever). Production, stock and workflow history are never deleted.
* Removing an order that has production history archives it instead of erasing it (the history is immutable by design).
* The Flutter changes of V2.2 were not compiled in the build environment (see `26_Testing_Report`).


## V2.3 limitations (honest list)
- **App screens not built** for: recording training, setting shared-task contributions, setting skill requirements, XP adjustments, manual badges, verifying pending XP (all available through the API; see guide 38). The new screens are syntax-checked only, not compiled (the Dart core under them is type-checked and was run live).
- **Corrections** do not reverse material / stock consumption (flagged `material_adjustment_needed`); corrections of shared-task entries change quantities but not XP (use `/xp/adjust`).
- **Duplicate entries** typed by hand are flagged, not blocked (offline retries are blocked by `client_op_id` as before).
- **Productivity** is approximate: elapsed time between a person's updates on a task, capped at 4 hours, minus machine downtime. Batches entered late look slower. Unmeasurable = neutral.
- **Skill rating** is not re-fed by corrections; there is no screen to retire or reset a rating.
- **Not measured at all:** attendance, safety compliance, material shortages (the dashboard says so).
- **Complexity** is the existing 1-10 number on each process (not per-job); the engine caps it at `max_complexity` (default 5).
- Machine downtime records have no reason category; the "machine failure" class exists only on corrections.
- Employee department change: ratings follow the person (they are per employee and process, not per department); no department-specific history view.
- Windows scripts, Docker, APK build and real phones were not tested (as in V2.2).
