# Department Consumption

Record where material went: **issue** sheets from the store to a department (optionally against an order and component), and
**return** unused sheets.

`POST /sheet-inventory/issue` - item, quantity, department, purpose (required), optional employee, order, component.
The ledger row stores material, grade, thickness, sheet dimensions (via the item), quantity, department, employee (who did it and
optionally who received it), order, component, purpose and timestamp. A component must belong to the given order. Needs a live connection.

`POST /sheet-inventory/return` - a department can only return what it was issued (net of earlier returns).

Production consumption (a stage that consumes material from a reservation) is recorded automatically with the employee's department,
the order, the component and the stage name as purpose.

**Rule: record a sheet either as an ISSUE to a department or as production CONSUMPTION from a reservation - not both - or it is
counted twice in the reports.**

## Reports (JSON, Excel `?format=xlsx`, PDF `?format=pdf`; permission `reports.read`)
`consumption-by-department`, `consumption-by-order`, `consumption-by-component`, `inventory-movement`, `material-shortages`.
Net sheets = issued + consumed + scrapped - returned; weight is shown in kg. Date range and department filters apply.
