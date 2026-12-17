# Factory Tantra app 3.1 (source changes)
* Part sheet: BENDING REQUIRED / NOT REQUIRED banner + switch (needs `workflow.configure`), part status and route.
* New part dialog: bending switch.
* Order detail: parts and bending counts, order date; "BEND" tag on parts that need it.
* Excel review: detected bending column, counts, column picker, per row Excel value -> status, one-tap correction; unclear rows block Approve.
* `ComponentItem` / `ExcelChange` / `ExcelDecisionSet` read and send the new fields.
NOT verified: `flutter pub get/analyze/test/build` and any device run (no Flutter SDK available). Syntax of the five changed files was
parsed with the Dart SDK and `test/excel_bending_test.dart` logic was executed with plain Dart; the screens were never compiled.
