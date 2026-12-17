# Drawing Vault

Local reference-PDF library, scanning, aliases, matching, approval and revisions. (Merges the former Drawing Vault, PDF indexing, revision and folder-setup guides; V4.0 adds the folder browser, aliases and hierarchy matching.)

## Library layout and registration
Keep one root such as `D:\Factory Tantra\Ref PDF` with sub-folders Company / Product / Variant containing the PDFs (names and depth may vary). Register **one root**; all PDFs below it are indexed recursively. Workers never need individual uploads.

1. Owner/developer sets `DRAWING_ALLOWED_ROOTS` in `.env` (`;`-separated) and restarts. The server account must be able to read these folders.
2. Administrator: *Drawing Vault > Browse Drawing Library* (`GET /drawings/browse?path=`) lists **sub-folders only, inside approved roots only**; a symlink pointing outside a root is invisible, `..` is refused, and without approved roots the browser is disabled with an explanation.
3. *Register this folder & scan* (`POST /drawings/folders`, `POST /drawings/scan`).
Registration checks (V3.1, unchanged): absolute path, no `..`/`~`, exists, readable, no overlap with another registered folder; with `DRAWING_ALLOWED_ROOTS` set anything outside (including via symlink) is refused. Folders can be tied to one order (order folders) or be library roots.

## Scanning
On demand (`POST /drawings/scan`, `full=true` re-hashes) and every `DRAWING_SCAN_MINUTES` (default 30; first run 60 s after start). Only size and modification time are checked; unchanged files are not re-read. Detects: **new**, **modified** (new version indexed, old row kept, links get a review note and are **not** switched), **moved/renamed** (same content, same identity, links kept), **missing** (marked, never deleted; not marked if the drive is unreachable), **duplicates** (reported). Text of the first 5 pages is extracted (PyMuPDF); **OCR is not available**.
Status (`GET /drawings/library/status`): last scan, PDFs indexed, new, modified, moved, missing, duplicates, unmatched, scan errors. The last scan summary is stored, so it survives restarts.

## Aliases (administrator-managed)
Kinds: company, product, variant. `POST/PATCH/DELETE /drawings/aliases`. Example: *ABC Ind.* and *ABC Industries Pvt Ltd* mean *ABC Industries*. Rules: spaces/punctuation/case are ignored when comparing; no chains (a canonical name cannot itself be an alias); duplicates refused. `GET /drawings/library/names?kind=` lists folder names found in the library and whether each is mapped. Removing an alias affects only future matching; approved links are untouched. All changes are audited.

## Matching
Signals: drawing number, file name, order number in the path, company folder, product folder, variant folder (through aliases), component text, existing links.
Outcomes (`GET /drawings/orders/{id}/availability`): `ok`, `unique_match_available` (eligible for automatic linking), `choose` (several candidates: an administrator must pick), `no_drawing_found`, `missing_on_server`, `changed_pending_approval`.
- Several exact matches are narrowed to one by company, then product, then variant evidence; identical copies of one file count as one drawing.
- A drawing inside a **different known company's folder** is never "unique".
- **Uncertain matches are never linked automatically.** `POST /drawings/orders/{id}/link-unique` links only certain matches; `POST /drawings/links` is the administrator's explicit choice.
Candidate details shown: file name, company, product, variant, drawing number, revision, folder, PDF preview. `GET /drawings/library/unmatched` lists indexed drawings not linked to any part.

## Revisions
The active approved drawing of a part is its single active link (linking is the approval; who/when recorded). Replacing an approved drawing needs `replace=true` and a reason; the old link stays as superseded. If a PDF changes on disk, workers see "changed - not approved" until an administrator links the new version. Revision text (`_RevB`, "Rev B") is guessed and must be confirmed. Not implemented: automatic notification when a revision arrives; stored "revision used" on each production entry.

## Workers
Workers see states and plain messages only, never server paths or candidate lists, and open drawings through the authenticated viewer (`/drawings/{id}/file`, `/drawings/components/{id}/file`). Android and desktop show the same states.

---
## V4.1 additions: how every part of an order opens its PDF
**The chain:** approved folder (set in `.env`) -> **Browse Drawing Library** and register -> scan (every PDF below the folder) -> the system reads the **drawing number from the file name** -> an order's part is matched by its drawing number -> **Link all certain matches** (only matches with exactly one PDF are linked automatically; uncertain ones are left for a person) -> workers press **Open drawing** on the part.
* File names that match: `BR-101.pdf`, `BR-101 Rev A.pdf`, `BR-102_RevB.pdf`, `BR-105 R2.pdf`, `BR-105_v3.pdf`, `BR-105 (2).pdf`.
* **Who can open a drawing:** managers; anyone on one of the part's tasks (including shared work); anyone who worked on it; and employees of a department that has an open stage on the part.
* **Renamed or moved** PDFs are recognised (same content) and links keep working; **deleted** PDFs show a clear message and the order shows "missing".
* **Check** on a folder reports the number of PDFs found, or what it found instead. The status banner names the `.env` file the server really read.
* **Remove** only deactivates a folder (drawings and links stay). It is listed as *removed*; **Re-activate**, or register it again from the browser, to bring it back.
* The server never shows folders outside the approved roots.
