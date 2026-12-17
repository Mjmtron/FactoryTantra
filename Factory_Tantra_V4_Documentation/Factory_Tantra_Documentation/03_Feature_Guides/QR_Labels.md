# QR Labels and Inspection

**One label per part per order.** An order with A001 x100, A002 x50, A003 x25, A004 x200 gets 4 labels, not 375. `POST /orders/{id}/labels/pdf` (needs `labels.print` or `orders.write`; desktop: *QR Labels > Generate label PDF*).

- **Identity:** each part gets one `part_labels` row with a random 96-bit token; QR text `TANTRA:L:<TOKEN>`; no database id inside, not guessable. Regenerating prints the **same** codes (`print_count` rises), so labels already attached stay valid. Old `TANTRA:C:<id>` stickers still scan.
- **Duplicate drawing numbers** in one order answer 409; choose `duplicate_policy`: `separate` or `merge`. Nothing is merged silently.
- **Layout:** 85.6 x 54 mm labels, A4 portrait 2 x 5 = 10 per sheet, grey crop guides, vector QR (error correction Q). Print at **100 % / actual size**. Text outside Latin-1 (for example Devanagari) prints as `?`.
- **Scan:** `GET /scan?code=` (phone: Scan QR) opens the part within its order: company, order, delivery date, drawing, quantity, material, status, history, inspection record. Normal permissions apply.
- **Inspection:** `POST /components/{id}/inspections` (`passed | failed | rework_required`); append-only (database trigger); failed/rework need remarks and raise an urgent notice. Inspection does not change quantities or XP.
