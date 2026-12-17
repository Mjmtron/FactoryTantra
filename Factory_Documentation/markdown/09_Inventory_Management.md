# Inventory Management

Sheet stock is organised **MATERIAL -> GRADE -> THICKNESS -> SHEET SIZE -> QUANTITY** (app: Stock tab -> Sheets).
Other items (consumables etc.) stay in the Stock tab -> Other items.

## Units - never mixed
Dimensions and thickness in **millimetres**, weight in **kilograms**, quantity in **sheets**, area in m2. Feet are converted once on entry
(1 ft = 304.8 mm).

## ADD SHEET STOCK
Material, Grade, Thickness, Sheet size (4 x 8 ft, 5 x 10 ft or custom mm), Quantity, Warehouse / location, optional supplier and
purchase reference. Needs a live connection (stock is validated and stored on the server). The thickness must lie inside the
material's specification range. The same specification + size + location always accumulates in one row. Entry is idempotent when the app
sends a `client_op_id`.

## Display
Grouped by material (expand / collapse); per row: grade, thickness, size, location, quantity, reserved, available, damaged (from the ledger),
sheet area, total area, weight per sheet, total weight. Filters: material, grade, thickness, size, location, availability
(in stock / out of stock / low stock).

## Calculations (all on the server)
`sheet area = length x width / 1,000,000` m2; `weight per sheet = length x width x thickness x density`; total weight is tracked by the ledger.
Density comes from the material (SS 304 7.93, SS 316 7.98, MS 7.85, Aluminium 2.70, Copper 8.96, Brass 8.50, GI 7.85 g/cm3; editable).

## Immutable ledger
Kinds: `purchase`, `receipt`, `issue`, `consume`, `return`, `damage`, `scrap`, `adjust_in`, `adjust_out`, `reserve`, `release`,
`transfer_in/out`. Rows are never edited or deleted (database triggers forbid it). A correction is a new **adjustment** with a mandatory
reason (`POST /sheet-inventory/{id}/adjust`, either `delta` or `new_quantity`). Stock never goes negative; reserved stock cannot be taken.

## Reservation
Components with material and thickness reserve sheets (estimate at 75% nesting yield, not real nesting). Material shortages are
listed on the order dashboard and in the `material-shortages` report.


## Removing stock (V2.2)
Open an item -> **Remove item** (sheet stock: the item dialog -> **REMOVE**). Rules: reserved stock blocks removal (release first); remaining stock is **written off through the ledger**
(an `adjust_out` row "Removed from stock list") so totals stay truthful; the item then disappears from lists, shortages and the dashboard. If the item has no ledger rows at all it is erased;
otherwise it is archived (reports and history still show it). Adding the same material / thickness / size / location again brings the old row back instead of creating a duplicate.
Administrators earn a little XP for manual stock updates (V2.2); production consumption earns none.
