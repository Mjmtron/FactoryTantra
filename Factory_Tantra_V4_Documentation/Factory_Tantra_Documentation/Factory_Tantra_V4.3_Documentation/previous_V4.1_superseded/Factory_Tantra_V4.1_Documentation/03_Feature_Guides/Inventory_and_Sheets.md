# Inventory and Sheet Management

Every change to stock is a **recorded movement**. Balances are never typed over, and history cannot be edited.

## Inventory (consumables, gas, wire, hardware...)
* **Add material**: category, name, unit, location, minimum stock, opening quantity (recorded as the first movement).
* **Add / use**: incoming stock, consumption, removal, damage, scrap, reserve, release, each with a note.
* **Count**: enter what is really on the shelf; the difference is recorded as a correction with your reason (old balance stays in the history).
* **Edit** changes name, unit, minimum. **History** shows every movement. Filters: category, low stock only, search; **CSV** exports the table. A banner lists items at or below minimum.
* Stock *value* is not shown: unit prices are not stored on stock items and the system will not guess them.

## Sheet Management
Sheet stock is grouped by material (SS, MS, Aluminium, Copper, Brass, GI), with grade, thickness, size (standard **4 x 8 ft** and **5 x 10 ft**, other sizes can be entered), location and quantities:
**Available**, **Reserved** (kept for an order), **Used** (consumed or issued, minus returns), **Damaged**, **Remaining**.
* **Add sheet stock** (a delivery): material and grade, thickness (the allowed range of the grade is shown), size, quantity, location, supplier, purchase reference.
* **Issue** to a department (with purpose and optional order) and **Return**; **Count** to correct the number with a reason; **History** for every movement; filters by material, thickness, size, location, availability; **Export CSV**.
* Production consumption is posted from the order flow and appears in **Used** and in the history.
The existing material specifications and thickness ranges are unchanged.
