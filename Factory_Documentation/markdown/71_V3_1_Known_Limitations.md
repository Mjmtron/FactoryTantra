# 71. Known limitations of V3.1 (read before relying on it)

**Not verified / not executed**
* The Flutter app was **not compiled or run** (no Flutter SDK available): no `flutter pub get/analyze/test/build apk`, no device test. New Dart files were only parsed with the Dart parser. `test/v31_order_api_test.dart` was written but **not executed**.
* Physical printing: QR decoding was verified by rendering the PDF at 300 and 150 dpi (with blur) and decoding with OpenCV. No real printer, paper or phone camera was tested.
* Windows paths / UNC shares: the validation logic is covered on Linux (path rules, symlinks, duplicates, time-out of a dead share); a real `\\server\share` on Windows was not exercised.
* Real factory data: XP numbers, notification volume and the new defaults have not been observed in production.

**Design limits**
* A stage is "complete" only when every eligible part has finished it. With piecewise flow (opt-in per process) the next stage can start on finished parts, but the handover announcement still happens once, at stage completion. If a new part is added after a stage already completed, no second completion/handover event is produced for that stage.
* Order XP: shares come from logged finished pieces. The V2.3 manual contribution split and the "require verification" XP mode are not applied to order milestones (awards go straight to earned XP). A person who completes a stage after the XP was already paid (e.g. after a re-open) earns nothing for it. Per-employee `daily_cap` can reduce a share (recorded in `order_xp_awards.details.capped`).
* Piece-count achievements (first update, 100 pieces) are disabled in `order` mode; the streak achievement remains.
* Labels: one label per part; container splits (two boxes for one part) need two stickers - print the PDF twice or copy the label. Text outside Latin-1 prints as `?`. The quantity on a label is a snapshot: if the order quantity changes later, reprint.
* Duplicate drawing numbers: choosing `merge` makes the later parts alias the first label; scanning shows the first part. Identity decisions are not reversible once labels exist.
* Inspection records quantities checked but does not change production quantities, create rework tasks, or give XP. A failed inspection raises a notice and a history line; reworking is still done with the normal rework entry.
* Inspector rights come from `inspection.record` or eligibility for a process named "Inspection" - there is no separate inspector role.
* `DRAWING_ALLOWED_ROOTS` is empty by default (any folder an administrator names). Set it for a stricter policy.
* Notification preferences: no per-employee mute settings exist in the product, so none are applied; role-based recipients are used.
* Workload: for whole-order processes the limit counts order stages; for individual processes it counts parts (unchanged).
* The generated PDF/DOCX versions of guides 62-71 and this file were not produced (Markdown only); guides 00-61 keep their earlier PDF/DOCX.
