# PDF indexing configuration

* **Register folders:** `POST /drawings/folders`. Deactivate with `DELETE /drawings/folders/{id}` (nothing indexed is deleted).
* **When it scans:** on demand (`POST /drawings/scan`, optional `folder_id`, `full=true` to re-hash everything) and every
  `DRAWING_SCAN_MINUTES` (default 30; 0 = only on demand), first run 60 s after start-up (so it resumes after a restart).
  A scan only checks size and modification time; unchanged files are **not** re-read.
* **What a scan detects:** new files; **modified** (same path, new content: a new version is indexed, the old row is kept as
  history, links to the old version get a review note and are *not* switched); **moved** (same content, new path: same identity, links kept);
  **missing** (marked missing, never deleted; reappearing files are reactivated); **duplicates** (same content, reported).
* **Safety:** if the folder is not reachable (drive offline), nothing is marked missing.
* **Extraction:** PyMuPDF text of the first 5 pages. **OCR is not available**: a scan without a text layer is indexed, flagged
  "confirm manually", and text search finds nothing in it.
* **Speed (development sandbox, 1 CPU, small files):** 300 PDFs indexed in 0.94 s (3.1 ms per file); an unchanged re-scan took
  46 ms; a search 24 ms; a page rendered in 42 ms. Real drawings are larger; expect more.
* **Not implemented:** operating-system file-change notifications (the timer replaces them).
