# Stock Valuation (owner / finance only)

**What it does.** Shows what the stock on hand is worth. Menu: **Stock Value** (needs `finance.read`). Setting prices needs `finance.write`. The **Admin role has neither**, and the normal inventory screens and API never return a price.

## Rules (chosen defaults - change `GET /inventory/valuation` in `app/api/inventory.py` if the owner decides otherwise)
1. Value = **quantity on hand x the item's current unit price** (not average cost or FIFO). The price is per stock unit: per sheet for sheets, per cylinder/unit for other items.
2. Reserved stock still counts. Removed (archived) items are left out unless "Include removed items" is ticked.
3. Items with **no price show "no price" and are never counted as zero** in the total; the screen shows how many there are.
4. A price of 0 is allowed; clearing the field makes the item unpriced again.
5. Every price change is audited (old value, new value, note). Setting the same price again changes nothing. Bulk price setting is all-or-nothing.

## API
`GET /inventory/valuation` - `PUT /inventory/{id}/price` - `PUT /inventory/prices` (bulk, up to 500).
