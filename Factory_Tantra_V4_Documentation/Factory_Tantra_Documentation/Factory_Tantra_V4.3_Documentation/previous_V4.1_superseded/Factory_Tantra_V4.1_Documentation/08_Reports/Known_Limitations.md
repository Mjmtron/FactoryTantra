# Known Limitations (V4.1)

1. **Not run on Windows.** Everything was tested on Linux. The Windows installer, service account, Task Scheduler, firewall, power settings and Windows paths (drive letters, spaces, network shares, OneDrive) are written and reviewed but unproven. Use *Check* in the Drawing Vault and the checklist in the Installation Guide.
2. **Android not compiled.** The V4.1 Android changes (Join, "N working", Team sheet, version 4.1.0) could not be built (no Flutter SDK). Run `flutter analyze` and `flutter test`, then the manual checks in the Test Report.
3. **Drawing Vault on the factory PC** could not be reproduced from here. V4.1 makes the server report the `.env` file it read, the approved roots it loaded and what a folder contains, so the cause can be seen in one look.
4. **Cancelled-order XP** uses the recommended default (stage pool x completed/ordered pieces). If the owner wants another rule it is one function (`settle_cancelled`). If a cancelled order is re-opened and finished, stages already paid are not paid again.
5. **XP estimates** (pending XP) are estimates; the pool is only fixed when the stage is handed over.
6. **No stock valuation** (no unit prices stored). **No per-task department override.**
7. **Daily-cap carry-over timing:** carried XP is released when the person opens their XP screen or is next awarded, not by a background clock.
8. **Dev proxy:** the Vite dev server forwards a fixed list of API paths (`vite.config.ts`). A new API path needs adding there (the production build served by the server has no such list).
9. **Joining a task is permanent** by design; an administrator cannot remove a participant (history and XP depend on it). A wrongly added person is corrected with a correction, not removal.

## Update to V4.1 (drawings, task departments, stock value)
* Item 6 above is now closed: stock valuation and per-task department access exist (see the feature guides). Stock value uses the current unit price, not average cost or FIFO.
* **Android** pending-XP card and notification multi-select were not compiled (no Flutter SDK). Run `flutter analyze` and `flutter test`.
* **Windows installer** was reviewed and the database upgrade rehearsed, but the installer was not run on Windows.
* **In-app Help Centre** has no topics yet for Order Drawings, Task Department Access or Stock Value; the guides in `03_Feature_Guides` are the documentation.
* **Automatic task assignment** ignores departments added to a single task (they take it by claiming).
* The drawing search is limited to the order's folder when it has one; use `scope=all` to look wider.
