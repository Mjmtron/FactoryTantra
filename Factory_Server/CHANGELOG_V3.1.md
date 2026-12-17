# Factory Tantra Server 3.1.0

## Fixed
* **Deleting an order left its sub-orders behind and blocked the next order.** Root cause: the append-only trigger on `workflow_history`
  rejected the cascade delete that every part triggers, so removal always fell back to "archive" and kept the globally-unique sub-order numbers.
  Now: orders with no protected history are erased completely in one transaction; archived orders release their order and sub-order numbers.

## Added
* Per-part bending: `components.bending_required`, `PUT /components/{id}/bending`, `bending_required` on component create, copied on duplicate.
* Order detail returns `parts_total`, `bending_parts`, `parts[]` (route, status, bending) and consolidated progress.
* Excel (preview/approve flow and flat importer): bending column detection by name and values, value normaliser, preview per row,
  unclear values need a decision (`bending` in approve decisions), column choice, export/template include the Bending column.
* Delete/archive responses: `removed` counts and `kept_because`.

## Database - migration 0015 (additive, reversible to 0014)
See guide 61. Verified: upgrade of a v3.0-state database with data, downgrade, re-upgrade.

## Tests
`tests/test_v31_parts_bending.py` (59 tests: request tests A-G, Excel flows, started-bending protection, permissions, migration with data).
Three older tests were adapted for intentionally added fields (export gets a trailing `bending` column; delete response gains keys).

## Behaviour decisions to confirm
* A blank bending cell on an EXISTING part in a revised sheet means "leave unchanged"; on a NEW part it means "not required".
* A bending step that has already started cannot be switched off (409).
* Orders with production or stock-ledger history are archived (not erased) - the immutable-ledger rule is unchanged.
