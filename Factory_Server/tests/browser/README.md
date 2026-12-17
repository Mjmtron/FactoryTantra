# Browser tests (Playwright) used for V4.1

Real desktop + real server + real database. They are scripts, not part of `pytest`.
Prerequisites: server on :8000 and `npm run dev` on :5173; owner `mjs` / `Owner@12345!`; for some scripts employees `rajesh`, `suresh`, `mahesh` (job title with Laser Cutting) and `admin1` (role admin), password `Passw0rd!x`; `DRAWING_ALLOWED_ROOTS` set for `e2e_draw.py`.
Scripts: e2e_ui (audit search, QR labels, quality tabs), e2e_shared (3 employees share a task), e2e_dept, e2e_roles, e2e_draw (drawing chain), e2e_screens (notifications, inventory, sheets, profitability), e2e_mach (machines), e2e_qc (quality control; last edited, not re-run to completion).
They were written for a scratch database and create data; do not run them against production data.
