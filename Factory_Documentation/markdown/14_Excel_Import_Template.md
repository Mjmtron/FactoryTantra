# Excel Import Template

Download: app Orders -> Excel sync, or `GET /excel/template` (an .xlsx with example rows and an Instructions sheet).
Accepted files: **.xlsx, .xls, .csv** (max 10 MB, **one order per file**).

| Column | Required | Meaning |
|---|:-:|---|
| Order Number | yes* | Order identifier |
| Sub-order Number | yes* | Product / sub-order identifier |
| Part Number | no | Customer part number - how a later revision finds the same component |
| Part Name | yes | Component name |
| Description | no | Free text |
| Quantity | yes | Whole number > 0 |
| Material | no | SS / MS / Aluminium / Copper / Brass / GI or a configured material (`SS304` also works) |
| Grade | no | 304 / 316 / Standard ... (needed when the material has several grades) |
| Thickness | no | mm |
| Sheet Size | no | `4 x 8`, `5 x 10` (feet) or custom mm such as `1000 x 2000` |
| Drawing Number | no | Drawing reference |
| Drawing Revision | no | Revision label |
| Component ID | no | Factory Tantra's internal id; leave blank unless re-uploading an export |
| Company | no | Only needed when the order does not exist yet |
| Bending | no | Does THIS part need bending? Yes / Y / 1 / Bend = yes; No / N / 0 / blank = no. Any heading like *Bend Required* or *Bending Y/N* is found automatically - see guide 61 |

\* Not needed as columns when the order number is typed in the upload screen (or found in the sheet's title lines) - see below.
Blank cells on an existing component mean **leave unchanged**.

## Customer layouts (annexures)
- **Title lines above the table** ("Project : 9082", "Annexure : F-528/26-27", "Date ...") are skipped: the header row is detected
  automatically and `label : value` lines are read, so `Project` provides the order number.
- **No Order / Sub-order column**: type the order number in the upload screen (or pick an existing order when revising).
  The default sub-order is `<order>-1`, or type your own.
- **No Part Number column**: the **Drawing Number is the part's identity**, the whole string (`9082A.401.001.134A` and `...134B` stay
  different parts). If a trailing letter is a revision in your customer's numbering, tell the developer - it is not parsed as one.
- Headers are recognised by synonyms (Description -> Part Name, MOC -> Material, Qty, Drg No, Remark -> Description, ...). Anything not recognised
  is mapped by hand in the column-mapping step; the mapping is stored with the revision.
- No thickness or sheet-size column: the parts are created with a warning ("no thickness - stock check skipped"). Fill the values later with the
  bulk editor.
