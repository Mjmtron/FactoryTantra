# Orders and Excel Import

How an order is structured, how Excel files create and revise it, and how bending is detected. (Merges the former guides on orders, parts/bending, Excel template, Excel sync and Excel import.)

## Order structure
One customer order = one **order** (company, order number, due date, priority). It contains **sub-orders/products**, each with **parts** (components): drawing number, part number, name, material, grade, thickness, size, required quantity, and whether bending is required. A part has its own **route** of process steps (see [Production Workflow](Production_Workflow.md)). Parts are never listed as orders and are not tasks themselves.

`GET /orders/{id}` returns progress, `parts_total`, `bending_parts` and a parts list. Deleting an order removes it and everything that belongs only to it in one transaction; if production history, corrections or stock-ledger rows point at it, it is **archived** instead (history is never deleted).

## Excel import (desktop: Excel Import; phone: Orders > Excel sync)
Nothing changes until an administrator approves a preview.
1. **Choose the file** (.xlsx, .xls, .csv, up to 10 MB). `POST /excel/inspect` reads the header row, proposes a column mapping and lists bending-column candidates.
2. **Company / order number.** Pick the company for a new order; check the order number.
3. **Preview** (`POST /excel/preview`): the file is compared with the database; the original file, its SHA-256 and every change are stored; **no order data is touched**. Rows are *new, update, unchanged, missing, duplicate, ambiguous, error* with old -> new values.
4. **Decide, then approve or reject** (`/excel/sessions/{id}/approve|reject`). Approval is **one transaction, all or nothing**. **Any error row blocks the whole import**: fix the spreadsheet and preview again.
5. **History:** `GET /excel/sessions`.

Template: `GET /excel/template` (desktop button *Download template*).

### How a row is matched to an existing part
1. Internal component ID (if the file has it). 2. Customer part number inside the same order and sub-order (or the drawing number when there is no part-number column). 3. Optional rule: drawing number plus exact name. **Names alone never merge records.** An unmatched-but-ambiguous row waits for your choice (*new*, *skip*, *link to part #n*). Importing the same sheet twice shows rows as *unchanged*, so duplicate orders are not created.

### Errors that block approval
Duplicate rows in the file, unknown ids, unknown materials, thickness outside the material's range, unreadable sheet size, non-integer quantity.

### Revision rules (re-importing a changed sheet)
- Quantity up: required quantity grows, completed production is never reset (required 100, done 40, Excel 150 -> pending 110).
- Quantity below what is already completed: you must choose *set to completed amount* or *skip*.
- Material/grade/thickness/size change: shown old -> new; if manufacturing started or material was issued, the affected processes are listed and you must approve explicitly; reservations are released.
- A blank cell means "leave unchanged".

## Bending
Bending is decided **per part** (`components.bending_required`, source: default / manual / excel / template / migrated).
- `PUT /components/{id}/bending {"required": true|false, "reason": "..."}` (needs `workflow.configure`) adds, re-enables or switches off ONE bending step on ONE part (after Laser Cutting). Switching off keeps the step with history; switching on re-uses it. A bending step with recorded production or in progress **cannot** be switched off (409).
- **Excel detection.** A column is recognised by its heading (Bending, Bend, Bending Required, Bend Required, Bending Status, Bending Process, Bending Y/N, Bending Applicable and similar). Columns whose *values* are not yes/no (Bend Radius, Bending Angle) are refused. If two columns qualify you pick one.
- **Values:** required = 1, YES, Y, TRUE, BEND, BENDING, REQUIRED, "with bending", ticks; not required = 0, NO, N, FALSE, NOT REQUIRED, N/A, **blank**, NULL; anything else (maybe, TBD, 90, ?) is *unclear*: the row waits and approval is refused until you choose `required` or `not_required`.
- On revisions a blank bending cell means unchanged; an explicit No switches it off unless bending already started.

## Common problems
See [Troubleshooting](../05_Maintenance/Troubleshooting.md) (import rejected, mapping errors, file too large).
