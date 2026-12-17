# Excel Synchronisation and Revision Management

Excel is the main bulk-update mechanism. **Nothing changes until an administrator approves a preview.**

## Flow (app: Orders -> Excel sync, or an order -> Revise from Excel)
1. Choose the file. The server reads the header row and suggests the column mapping (`POST /excel/inspect`).
2. Enter / confirm the order number (or pick the order), company for a new order, optional template for new components.
3. **Preview** (`POST /excel/preview`): the file is compared with the database; the original file, its SHA-256 and every detected
   change are stored; **no order data is touched**.
4. Review, decide where asked, **Approve** (`POST /excel/sessions/{id}/approve`) or **Reject**. Approval applies everything in one
   transaction, all or nothing.

## Component identity (matching)
1. Internal Component ID (when the file has it) - it never changes.
2. Customer Part Number inside the same order and sub-order (or the Drawing Number when there is no part-number column).
3. Optional explicit rule `drawing_name` (drawing number + exact name).
Names alone never merge records. If a row cannot be matched safely it is **ambiguous**: choose *new*, *skip* or *link to component #n*.
Duplicate rows in the file, unknown ids, unknown materials, bad thickness (outside the specification range), unreadable sheet size or a
non-integer quantity are **errors**: the whole file cannot be approved until the Excel file is fixed.

## What the preview shows
New, updated, unchanged, missing, duplicate, ambiguous and error rows with counts of quantity, material, grade, thickness, sheet-size and
drawing changes, each with old -> new values.

## Revision rules
- **Quantity**: required 100, completed 40, Excel says 150 -> required 150, completed 40, pending 110. Completed production is never reset.
- **Quantity below what is already completed**: flagged; you must choose *set quantity to completed amount* or *skip*. No silent change.
- **Material / grade / thickness / sheet-size change**: old and new shown; if manufacturing has started or material was issued, the affected
  processes are listed and you must explicitly approve (or skip). Active reservations are released (re-check stock afterwards).
  The old specification is kept in the component's revision history (`GET /excel/components/{id}/revisions`).
- **Missing components** ("This component is missing from the uploaded revision. Please review before cancellation."): never deleted.
  Choose *keep* (default), *mark for review*, *cancel with a reason*, or *move to another sub-order*. Cancelling keeps production and inventory
  history; open steps without production are cancelled. A cancelled component that reappears must be reactivated explicitly.
  By default only sub-orders present in the file are checked for missing components.
- A preview becomes **stale** if any involved component changes before approval: the server refuses (409) and you upload again.
  Approving twice is refused.

## Revision history
Each applied upload gets a revision number per order. Stored: original file, uploader, date, detected changes, approved / rejected rows,
approval date and note. `GET /excel/sessions?order_number=`, download `GET /excel/sessions/{id}/file`, compare two uploads
`GET /excel/compare?a=&b=`.

## Bulk editor (select components -> edit shared fields)
`POST /bulk-edit/preview` shows the affected components and which need a decision; `POST /bulk-edit/apply` applies all or nothing.
Fields: quantity, material, thickness, sheet size (named or custom), drawing number / revision, description. The same rules as Excel apply
(completed production never reset, spec changes after start need a decision, old specs saved). **App status:** the server API is complete and
tested; there is **no bulk-editor screen in the app yet** (see `28_Known_Limitations`).
