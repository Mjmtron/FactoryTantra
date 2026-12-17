# Inventory and Materials

Sheet stock, material specifications, department consumption and general stock. (Merges the former inventory, material-specification and consumption guides.)

## Sheet stock
Organised **material -> grade -> thickness -> sheet size -> quantity**. Units are never mixed: millimetres, kilograms, sheets, m2 (1 ft = 304.8 mm, converted once on entry). **Add sheet stock** needs a live connection: material, grade, thickness (inside the material's specification range), size (4x8 ft, 5x10 ft or custom), quantity, location, optional supplier/purchase reference. The same specification + size + location accumulates in one row; `client_op_id` makes entry idempotent. Shown per row: quantity, reserved, available, damaged, sheet area, weight. Filters: material, grade, thickness, size, location, availability.

Calculations: sheet area = length x width / 1,000,000 m2; weight per sheet = length x width x thickness x density.

## General inventory (desktop: Inventory)
`/inventory` lists items with quantity, available quantity, minimum and a **low stock** flag. `POST /inventory/{id}/transactions` with kind `add` or `consume` (needs `inventory.write`). Every movement is an append-only ledger row; stock never changes without a record, and database CHECK constraints stop impossible stock.

## Material specifications
A material row is one material + grade (family, grade, density, thickness range). Defaults: SS 304/316 0.1-20 mm, MS 0.5-25, Aluminium 0.1-12, Copper/Brass/GI 0.5-6. These are specification ranges, not a promise of stock. Configure with `materials.configure` (`POST/PATCH /materials`, `PUT /materials/{id}/thicknesses`).

## Department consumption
`POST /sheet-inventory/issue` (item, quantity, department, purpose, optional employee/order/component) and `POST /sheet-inventory/return` (a department can only return what it was issued). Production consumption from a reservation is recorded automatically. **Record a sheet either as an issue to a department or as production consumption - not both - or reports count it twice.**
Reports (JSON, `?format=xlsx|pdf`, `reports.read`): consumption-by-department, consumption-by-order, consumption-by-component, inventory-movement, material-shortages.
