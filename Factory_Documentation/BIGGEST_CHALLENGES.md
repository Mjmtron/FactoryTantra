# The biggest challenges of the Factory Tantra project

Written from the project's own records (the V2.x/V3.x changelogs, the continuation file, the test history) and from the V3.1 work in this release. Where something is
a lesson rather than a recorded event, it is labelled as such. Nothing here is invented history.

## 1. No way to run the phone app while building it
**The challenge.** The Android app is Flutter, but every build environment used for the server work (sandboxed, with no access to the hosts that serve Flutter's engine
artifacts) could not install the Flutter SDK. So `flutter pub get`, `flutter analyze`, `flutter test`, `flutter build apk` and any device test were **never executed** in
V3.0, V3.1 (first build) or this release. All Flutter UI is therefore "written, syntax-parsed, not compiled".
**What was done.** A real Dart SDK (from conda-forge) was used to parse every changed file and to run pure-Dart logic; the server contract each screen depends on is covered by
server tests; every document says plainly "NOT verified". **What remains:** the first `flutter analyze` on a normal PC will find small errors; fix those before trusting any screen.
**Lesson.** A feature is not finished because its screen exists. Keep the rule from the continuation file: say "not verified" instead of "done".

## 2. Protecting history while letting people correct mistakes
**The challenge.** A factory needs honest records (production, XP, stock, workflow history) *and* the ability to fix typing mistakes and delete wrong orders. The answer
was append-only tables guarded by database triggers (`production_logs`, `inventory_transactions`, `workflow_history`, `xp_awards`, and in V3.1 `inspections`). That created a real bug (V3.1 first build): deleting an order
cascaded to `workflow_history`, the trigger rejected the cascade, every delete silently fell back to "archive", and the globally unique sub-order numbers stayed occupied - so *adding the next order failed*.
**What was done.** Root cause found (not just the symptom), fixed in migration 0015 and `services/removal.py`: orders without protected history are erased in one transaction; archived orders release their numbers.
**Lesson.** Immutability rules and cascade deletes collide; design the delete path and the trigger together, and test "delete, then recreate" explicitly.

## 3. Drawings that live outside the database
**The challenge (V3.0 Drawing Vault).** Drawings are PDFs in folders on the factory PC, renamed, moved, replaced and duplicated by people. The system must never show the wrong drawing, never link on a guess, and still be
fast with hundreds of PDFs. **What was done.** Index by hash so a moved file keeps its identity; a modified file becomes a new row and flags the old link for review; linking equals approval; uncertain matches are never auto-linked;
an unreachable folder marks nothing as missing; workers never see server paths. V3.1 added folder validation, an approved-directory policy, symlink and traversal refusal, a time limit for dead network shares, and per-order availability.
**Lesson.** "Never silently choose an uncertain match" had to be enforced in every layer (scan, suggestion, link, availability), and each needed its own test.

## 4. Order-level work versus part-level records (V3.1)
**The challenge.** The data model is Order > Sub-order > Part, and the workflow is per part. That is right for traceability but wrong for people: updating 30 parts one by one, 30 notifications,
30 XP awards, a dashboard of hundreds of cards. The V3.1 request was to add order-level behaviour **without** rebuilding anything or losing per-part history.
**What was done.** A transactional stage update that works on the whole order, a selection, or one part, uses a savepoint per part (each part is fully updated or untouched), reports updated / skipped / failed, and is idempotent;
one consolidated order event, one grouped notification, one handover. Per-part production logs stay immutable.
**The subtle part.** Several existing rules silently assumed "one task = one part": the *maximum active tasks* limit, automatic assignment (it scattered 30 nesting parts over several people), per-step "completed" notices, and per-piece XP.
Each had to be re-thought (count order stages for whole-order processes, keep one owner per stage, group the notices, move XP to milestones) and **14 existing tests that encoded the old assumptions were reviewed one by one**:
some were updated because the behaviour was intentionally changed, none were deleted or weakened to hide a failure.

## 5. XP that rewards the company, not the counter
**The challenge.** Per-piece XP makes people compete for part counts and makes an order of 100 parts worth 100 times an order of one. The owner's goal is teamwork and on-time orders. **What was done.** XP is paid once per
(order, stage) milestone, from a configurable formula whose size factor grows with the logarithm of the part count and is capped; the pool is split by real contribution; idempotency keys make double payment impossible;
a daily cap slows progression. **Open question for the owner:** the numbers (base 6, cap 2.0, daily cap 120) are reasoned defaults, not measured on your factory - watch the first weeks and tune.

## 6. Importing messy customer spreadsheets
**The challenge.** Customers send Excel files with inconsistent headings, blanks, "Yes / Y / 1 / True", extra columns and sometimes no bending column at all. A wrong guess creates wrong tasks for a whole order.
**What was done.** A value normaliser, a column detector that reports ambiguity instead of choosing, a preview with totals and per-row correction, and (V3.1) a forced explicit choice when the column is missing.
**A decision that changed.** The first V3.1 build treated a blank cell on an *existing* part as "leave unchanged"; the V3.1 specification says blank = not required. The code now follows the specification, and the preview shows such a row as a change so it can be skipped. Please confirm this is what you want.

## 7. Making a printed QR code trustworthy
**The challenge.** A label is printed, cut, stuck on a container, scanned weeks later, possibly regenerated. The code must be unguessable, stable across reprints, never one-per-piece, and must still scan after a poor print.
**What was done.** Random 96-bit tokens (no database ids), the same token on every reprint, vector QR with error correction Q and an uppercase alphanumeric payload (small symbol, large modules), an A4 grid computed from the real label size.
**How it was verified.** The generated PDF was rendered at 300 dpi and at 150 dpi with blur and decoded with an independent QR decoder (OpenCV); every label decoded to the right part. That is evidence, not a guarantee for every printer, ink and scanner.

## 8. Doing all of it on a self-hosted factory PC
**The challenge.** No cloud, no subscription, Windows factory computer, owner who is a hobby developer and wants plain-language answers. Constraints included PostgreSQL never exposed, a browser console with no build step,
remote access via a VPN or a proxy, and backups that are verified before any clean-up (Storage Guardian). Many of those pieces (Windows scripts, firewall, Task Scheduler, WireGuard) were only parse-checked, never run on Windows.
**Lesson.** The honest list of "not executed" items matters as much as the list of passing tests.

## 9. Keeping the test suite meaningful while behaviour evolves
The suite grew from 233 inherited tests to 299 (V3.0), 357 (V3.1 first build) and more in this release. Challenges: tests needed a PostgreSQL **superuser** (they disable triggers, create scratch databases, run pg_dump);
test runs take minutes; and some sandbox restarts killed the database mid-run, which looked like mass failures until the cause was found. Practical lessons: pin legacy behaviour with an explicit fixture (`legacy_xp`) instead of editing assertions,
and re-run the whole suite after every cross-cutting change.

## What is still the biggest risk
1. The app has not been compiled. 2. Windows deployment scripts have not run on Windows. 3. Order-XP numbers and the new defaults are untested with real production data. 4. Printing quality depends on your printer.
