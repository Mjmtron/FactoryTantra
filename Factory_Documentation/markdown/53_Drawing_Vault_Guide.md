# Drawing Vault

All drawings are PDFs on the server. The vault **reads** them where they are (it never moves, renames or edits a PDF) and keeps
a searchable index in the database.

* **Folders** you register are scanned for `*.pdf` (sub-folders included, hidden ones skipped).
* For each file the vault stores a SHA-256 fingerprint, size, page count, the first pages' text, and **guesses** drawing number,
  revision, material and thickness with a confidence value. Guesses are **unconfirmed** until an admin confirms them.
* A drawing reaches a worker only through a **link** from a component to a file, made or confirmed by an admin. Matching an order
  from Excel suggests files by drawing number / part number; **it never links an uncertain match**.
* Workers get the drawing through the Work tab, the task card and the order screen. Pages are drawn by the server (no PDF
  library on the phone). The phone never sees a server file path.
* Failures are explained: *no drawing linked*, *file missing / not found on the server*, *changed - not approved*.

API: `/drawings/...` (reference in guide 21). Permissions: `drawings.manage` (folders, scan, search, link, confirm); workers use
`/drawings/components/{id}...` and `/drawings/my-tasks`.
