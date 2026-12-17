# Factory Tantra V4.0: Desktop Frontend (source)

React 18 + TypeScript + Vite + Tailwind CSS + shadcn/ui-pattern components (cva, tailwind-merge, Radix) + Recharts.
It talks to the existing FastAPI backend (same origin) and is served by the backend at `/desktop/`.
Node.js is needed **only on the build computer**. Computers that open the app need just Chrome or Edge (and Tailscale for remote access).

## Build and install into the server
```bash
npm install            # once
npm run build          # type-checks, builds, writes dist/version.json
# copy the result into the server project (replace the folder contents):
#   dist/*  ->  <server>/Factory_Server/app/web/desktop/
```
Restart the server (or `restart_server.ps1`). Open `http://localhost:8000/desktop/` on the factory computer, or the server's Tailscale address followed by `/desktop/`.

## Develop
```bash
npm run dev            # http://localhost:5173/desktop/ ; API calls are proxied to http://127.0.0.1:8000
```
The dev proxy keeps the sign-in cookie first-party. Start the backend first.

## Tests
```bash
npm test               # 15 unit tests (vitest): permissions -> navigation, API client (refresh, CSRF header, errors), Markdown safety, DataTable
# Browser end-to-end (real Chromium via Playwright for Python) against a RUNNING server with demo data:
pip install playwright && playwright install chromium
BASE=http://127.0.0.1:8000 python3 e2e/e2e_desktop.py     # 18 scenarios, see e2e/E2E_NOTES.md for the required test data
```

## How it works
- **Sign-in:** `POST /auth/web/login`. The refresh token is an HttpOnly, SameSite=Strict cookie scoped to `/auth/web`; the short-lived access token is kept only in memory. Every cookie call sends `X-Tantra-Web: 1` (CSRF defence). Reloading the page re-obtains the access token from the cookie. Sign-out revokes the server session.
- **Roles:** the menu and routes come from the permissions in `/auth/me` (`src/lib/nav.ts`, `src/lib/auth.tsx`). The server enforces every permission; hiding a menu entry is convenience only.
- **Help:** guides and tutorials are fetched from the server's shared library (`/help/*`), the same content the Android app uses. Every screen has a Help button that opens its guide.
- **Content-Security-Policy:** same-origin scripts only; `blob:` is allowed for the authenticated PDF preview.

## Source map
`src/lib` (api, auth, nav, hooks, utils) · `src/components` (ui, Layout, DataTable, Page/Help/Tutorial, Markdown) · `src/pages` (Dashboard, Orders, ExcelImport, Employees, DrawingVault, Developer, MyWork, Help, Settings, Lists) · `src/test` · `e2e`.

## Known limits
See `Known_Limitations.md` in the documentation set. In short: report-style screens (Reports, Audit, Profitability, Storage, Quality, Sheets, Machines, Departments) are read-only tables built from the live API; editing for those is on the phone app / API in this release. The bundle is one 745 kB chunk (216 kB gzipped).
