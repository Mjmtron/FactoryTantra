# 65. QR cutout labels and inspection (V3.1)

## Rule: one label per part per order
`POST /orders/{id}/labels/pdf` (button **GENERATE CUTOUT LABELS** on the order screen; permission `labels.print` or `orders.write`).
An order with A001 x100, A002 x50, A003 x25, A004 x200 gets **4 labels, not 375**. A001 in another order is a different part with a different code.

## Identity
Each part gets one `part_labels` row with a random 96-bit token (20 characters A-Z2-7). The QR text is `TANTRA:L:<TOKEN>`; it contains no database id and cannot be guessed. Regenerating the PDF prints the **same**
codes (`print_count` increases) - labels already stuck on containers stay valid. Old `TANTRA:C:<id>` stickers still scan.
If two parts of one order share a drawing number the server answers **409** and lists them; you choose `duplicate_policy`: `separate` (different parts, one label each) or `merge` (one shared label). Nothing is merged silently.

## Layout
85.6 x 54 mm ID-card label: black header with the company name; order number, delivery date, **large drawing number**, part name, a small line `Qty | material | thickness`, and a 36 mm vector QR (error correction Q, 2-module quiet zone).
A4 portrait grid 2 x 5 = **10 labels per sheet** (landscape would give 9), centred, margins 19.4 mm / 13.5 mm (printer-safe minimum 8 mm), grey crop guides, no label ever split. 23 labels -> 3 pages.
Print at **100 % / "actual size"** (not "fit to page"), black & white is fine. Text outside Latin-1 (e.g. Devanagari) prints as `?` because the built-in PDF fonts are Latin-1.

## Scanning
`GET /scan?code=...` (Flutter **Scan QR**) opens the part inside its order: company, order, delivery date, drawing, part, quantity, material / thickness, status, workflow history and inspection record.
Authentication and permissions are the normal ones (`orders.read`).

## Inspection
`POST /components/{id}/inspections` `{result: passed|failed|rework_required, remarks, rework_instructions, quantity_checked}`; `GET` returns status and history. Statuses: Pending Inspection (default), Inspection Passed,
Inspection Failed, Rework Required. **Append-only** (a database trigger rejects UPDATE); the newest row is the current status. Failed / rework results need remarks (rework also instructions) and raise an individual urgent notice.
Authorised = holds `inspection.record` (admin by default) **or** is eligible for a process named "Inspection" (or `config.kind = "inspection"`): create that process and put it on an inspector's job title.
Inspection does not change production quantities or XP.
