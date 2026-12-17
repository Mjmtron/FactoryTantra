# Roadmap and Known Limitations

Written to be straightforward about the gap between the specification and what was delivered.

## 1. Not verified (must be tested by you)
- **Flutter UI / APK build.** 42 Dart files, ~5,000 lines. Parsed with the Dart formatter (no syntax errors), all imports resolve, and the non-UI core is analysed with
  **zero** issues and verified live. The widgets themselves were **never compiled** because the Flutter SDK could not be installed where this was built. Plan for a short
  fix-up session on first `flutter analyze`.
- Unit tests under `test/` were written but never executed.
- Windows scripts (`*.ps1`), Docker Compose, iOS, multi-phone behaviour on real Wi-Fi, WireGuard setup on your router.
- Real-device behaviour: battery optimisation, background WebSocket, low-end phone performance with 100-row bulk screens.

## 2. Specification items only partly implemented

| Spec item | Status |
|---|---|
| Worker: view drawings | Implemented as *list + open in phone's viewer* (no in-app PDF/DWG viewer) |
| Gamification: "daily missions" | One daily goal (pieces/day, `DAILY_GOAL_PIECES`) - not a set of multiple missions |
| Achievements | 4 built-in badges; no UI to define new ones (rows in `achievements`) |
| Reports filters | API supports date, company, department; the app screen exposes the date range only |
| Production history / audit viewing | API has it (`/tasks/{id}/logs`, workflow history, audit table); no dedicated app screens |
| Owner remote management | Orders, assignments, delivery dates, inventory, messages, alerts: yes. Order *editing* screen covers delivery date, suborders, components; other fields via API |
| Admin screens | No UI for: creating materials, inventory categories, roles/permissions, process-to-department mapping, process `config` (use `/docs` Swagger as owner) |
| Machine production history | Machine downtime/maintenance history via API; the app shows status and lets you report/set status only |
| Material planning | Reservation uses an **area / nesting-yield estimate** (default 75%), not a real nesting result. Real consumption is drawn at the stage flagged `consumes_material` |
| Extra material for remade pieces | Consumption draws only from the reservation; remakes beyond the estimate are not auto-deducted - record with a manual stock `remove` |
| Offline scope | Production updates, start, issue reports and cached task list. Inventory, orders and admin actions need a live connection **by design** |
| Push when app is closed | Notifications arrive in real time while the app runs and are pulled on open. No Android background push (would need a paid/third-party push service or a foreground service) |
| Offline login | The app can open offline only if you were signed in before (cached profile + tokens) |
| Excel import | One flat sheet (order, company, suborder, component...). Material must already exist |
| Duplicate order | Copies structure/workflow, not attachments/drawings |
| HTTPS | Not built into uvicorn by default; documented via Caddy/uvicorn flags. WireGuard encrypts the LAN-less path |
| PDF/Excel exports | Plain tabular reports (no charts/branding) |

## 3. Technical limitations
- **Single server process** (in-memory WebSocket hub and login rate-limit counters). Do not run several workers without a shared broker.
- Rate limiter state resets on restart.
- Remote access depends on your ISP (public IP / IPv6 / relay) - cannot be solved in software alone.
- JWT secret rotation logs everyone out.
- The app reads `orders.read` data for all orders (no per-order visibility rules).
- Large Excel files (>10 MB) are refused; the import is synchronous.
- Time zones: timestamps stored in UTC and shown in the phone's zone; "today" in dashboards/XP uses the **server's** date.

## 4. Suggested next steps (priority order)
1. Run `flutter analyze` + `flutter test`, fix compile issues, test on 2-3 real phones on the factory Wi-Fi (day-one pilot with one department).
2. Build admin screens for materials, categories, roles/permissions and process-department mapping.
3. In-app PDF viewer for drawings; thumbnails on task cards.
4. Real nesting integration or at least per-order manual sheet allocation; handle remake consumption automatically.
5. Android foreground service or self-hosted push (UnifiedPush/ntfy) for background alerts.
6. Reports: charts, scheduled email/PDF to the owner, OEE and cycle-time analytics.
7. Barcode/QR scanning for components and sheets (camera) to cut typing.
8. Shift calendars and attendance; per-process time tracking (start/stop timers) for true cycle-time data.
9. Customer-facing delivery tracking page; delivery challan/invoice PDFs.
10. Multi-factory support, and a read-only web dashboard for the owner.
11. Two-factor authentication; audit-log screen; per-order visibility.
12. High availability: second server with PostgreSQL replication (only if downtime becomes costly).
