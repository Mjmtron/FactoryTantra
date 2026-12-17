# Orders, Products and Process Templates

```
ORDER
 +- PRODUCT (sub-order)
     +- SUB-PRODUCT (component)
         +- MANUFACTURING PROCESS (step)
             +- TASK (the step assigned to an employee)
```
App: Orders -> open an order -> **Structure** icon. Everything is collapsed; tap a product, then a sub-product to load its processes.
Each process shows status, assigned employee, required / completed / rejected / pending, start and finish times, notes. Completed processes
are grouped under "Completed processes (n)". Search by name, part number or drawing number; filter by status (pending, in progress,
completed, delayed, cancelled). Processes are fetched only for opened sub-products, so orders with hundreds of components stay usable.
API: `GET /orders/{id}/tree`, `GET /orders/{id}/dashboard`.

## Order dashboard
Total products, total components, completed, in progress, pending, delayed (deadline passed), material shortages, overall progress.
Cancelled components are excluded from totals and from order completion.

## Process templates (reusable)
Example **MS Fabricated Product**: Laser Cutting, Bending, Welding, Grinding, Painting, Inspection (seeded; Welding, Grinding, Painting and
Inspection are added as optional processes that are not part of the default workflow).
- Manage: `POST /process-templates`, `PATCH /process-templates/{id}` (owner/admin, `orders.write`). A template must end with a **final**
  stage (production is only counted at a final stage). A process can appear once.
- Use: pick the template when creating a component (`template_id`), or choose it in the Excel sync screen for NEW components.
- The template is **copied** when the component is created. Editing or deactivating a template never changes existing components.
- After creation an admin can still add, remove, reorder, disable steps, change quantities, assign employees and set deadlines.

## QR codes
Each component has a QR (`TANTRA:C:<component id>`; the id never changes, so a printed label survives every Excel revision).
`GET /components/{id}/qr.png`; scanning (app: More -> Scan component QR) opens order, component, drawing, quantity, material,
thickness, processes and status (`GET /scan?code=`).

## Drawings
PDF drawings open in the in-app viewer (pinch-zoom, rotate, page navigation, thumbnails, revision picker). Pages are rendered by the
server. **DWG / DXF cannot be previewed**: upload a PDF export (the DWG stays downloadable). Revisions are separate uploads, newest first.

## Rework
`GET /rework` lists rejected / rework quantities per task with the last reason and the responsible employee. A rework quantity is closed
by recording a negative rework entry.


## Removing an order (V2.2)
Order screen -> menu (three dots) -> **Remove order** (owner and administrators). Completed and cancelled orders can always be removed; a running order that already has production recorded must be
cancelled first (so live work is never removed by accident); an order entered by mistake with no production can be removed at once. If nothing in the database refers to it the order is erased and its number
can be typed again; otherwise it is archived: hidden from every list, dashboard, report and employee task list, the number is released, and it is listed under the status filter **removed** where
**Restore order** brings it back (refused if the number has been reused). Reserved material is released first. The production history of an archived order is never deleted.
