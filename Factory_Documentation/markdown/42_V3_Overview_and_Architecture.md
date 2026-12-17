# Factory Tantra V3.0 - Overview and Architecture

V3.0 upgrades V2.3 in place. **Nothing was rebuilt**: the existing roles, orders, production tracking, XP, skills, inventory,
Excel synchronisation, QR codes, offline queue, backup and audit all keep working. V3 adds four migrations (0011-0014), all
additive, and these modules.

## What V3.0 adds - and how far each part got

| Area | Status | Where |
|---|---|---|
| **Drawing Vault** (PDF drawings found in folders you choose, linked to components, shown to the workers who need them) | Implemented and tested on the server; phone viewer written but **not compiled** | guides 53-55 |
| **Dynamic workflow** (per-component route: required / not required / skipped with reason; handover quantities) | Implemented and tested on the server | guide 56 |
| **Role workspaces** (CAD, Laser, Bender, Buffer, Packager, Transporter-ready) | Server implemented and tested; **Flutter screens written, not compiled** | guides 43-48 |
| **Storage Guardian** (clean-up, dashboard, backup verification/mirroring/restore test, DB health, archiving) | Implemented and tested | guides 57-58 |
| **Owner Console** (desktop browser): business overview, delay risk, bottlenecks, capacity, quality, utilisation, inventory, profitability, storage, security, CSV export | Implemented; tested in a simulated browser (jsdom), including through the HTTPS proxy | guide 51 |
| **Remote Owner Access** (LAN / VPN / HTTPS proxy / optional internet) | Configs and checker tested with a real Caddy proxy; **Windows scripts parse-checked only, not run on Windows** | guide 52 + the Remote Owner Access ZIP |
| **Order finance** (customer price, actual vs estimated costs, contribution) | Implemented; only shows what somebody entered | guide 51 |
| **Security** (browser sessions in HttpOnly cookies, failed-login audit and monitoring, security headers, HTTPS option) | Implemented and tested | guide 19 |

**Not built in V3.0** (see guide 28 for the full, honest list): OCR for scanned drawings, operating-system file watching,
nesting / DXF / CypCut tools, bend-angle and bend-sequence data, defect photographs and inspection records, label printing,
transporter screens, revision notifications, drawing revision stored on each production entry, and the new analytics inside the
**mobile** Owner screens (they are on the desktop console; the mobile owner screens are unchanged).

## Architecture

```
 Owner browser (desktop)  --HTTPS-->  Caddy (optional)  -->  FastAPI server  --> PostgreSQL (localhost only)
 Android app (all roles)  --HTTP(S) over Wi-Fi / VPN -->      |      \--> storage/ (attachments, logs, backups)
                                                              +--> Drawing Vault: reads PDFs in the folders you register
                                                              +--> Storage Guardian + retention (background tasks)
```
One server, one database, one set of business rules. The desktop console and the phone app call the same API; the console is
plain HTML/JavaScript served by the server itself (`/owner-console/`), with no build step and no external library.
Diagrams: `diagrams/architecture.png`, `diagrams/er_diagram.png`, `diagrams/v3_workflow.png`.

## Design rules that V3 kept
Additive migrations only; protected records are never edited or deleted (production logs, XP ledger, inventory
transactions, audit, quality / rework records, approved drawings and their link history, finance entries - a wrong finance entry is
**voided with a reason**, never edited); every important action writes an audit record; the server decides, the app only shows.
