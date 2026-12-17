# Material Specifications and Sheet Sizes

A **Material** row is one material + grade specification (e.g. family `SS`, grade `304`, name `SS 304`).

| Material | Grade | Specification range |
|---|---|---|
| SS | 304 | 0.1 - 20 mm |
| SS | 316 | 0.1 - 20 mm |
| MS | Standard | 0.5 - 25 mm |
| Aluminium | Standard | 0.1 - 12 mm |
| Copper | Standard | 0.5 - 6 mm |
| Brass | Standard | 0.5 - 6 mm |
| GI | Standard | 0.5 - 6 mm |

These are **specification ranges, not a promise that every thickness is in stock**. Each material also has a configurable list of
common thicknesses (shown as quick buttons in the stock form).

## Configure (owner and admin: permission `materials.configure`)
- Add a grade: `POST /materials` `{"name":"SS 310","family":"SS","grade":"310","density_g_cm3":7.9,"min_thickness_mm":0.5,"max_thickness_mm":10}`
  (duplicate family + grade is refused). Edit with `PATCH /materials/{id}`.
- Thickness list: `PUT /materials/{id}/thicknesses {"thicknesses_mm":[1,2,3]}` (must lie inside the range).
- The seeding is idempotent: it adds missing predefined materials, **never edits or removes** what you configured. An older material
  such as `SS304` is recognised and not duplicated.

## Sheet sizes
Standard: **4 x 8 ft = 2438.4 x 1219.2 mm**, **5 x 10 ft = 3048 x 1524 mm**. Add your own: `POST /sheet-sizes {"name":"Coil strip","length_mm":2500,"width_mm":1000}`
(orientation is normalised, duplicates refused). Custom dimensions can also be typed directly on a stock entry; a custom size equal to a
named size is recognised as that size.
