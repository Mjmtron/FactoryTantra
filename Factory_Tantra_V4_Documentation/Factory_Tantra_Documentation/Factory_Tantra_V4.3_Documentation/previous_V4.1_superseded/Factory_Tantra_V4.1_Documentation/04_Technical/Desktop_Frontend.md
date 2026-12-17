# Desktop Frontend

Source: `Factory_Tantra_V4.0_Desktop_Source.zip` (see its README). Production build: `Factory_Server/app/web/desktop`, served at `/desktop/`.

## Stack and layout
React 18, TypeScript (strict), Vite 5, Tailwind CSS 3, shadcn/ui-pattern components (cva + tailwind-merge + Radix, written in-repo), Recharts, React Router (basename `/desktop`).
`src/lib` api client, auth context, role-aware navigation, hooks, formatting; `src/components` UI kit, layout, DataTable, Markdown, Help/Tutorial; `src/pages` one file per area; `src/test` unit tests; `e2e` browser tests.

## Sign-in and sessions
`POST /auth/web/login` sets an **HttpOnly, SameSite=Strict** refresh cookie (path `/auth/web`; `Secure` when the request arrived over https, including behind a TLS-terminating proxy that sends `X-Forwarded-Proto`). The access token lives only in memory. All cookie calls send `X-Tantra-Web: 1` (CSRF defence). A reload re-obtains the token from the cookie; **sign-out revokes the server session** (verified by test). Browser sessions end after `WEB_SESSION_HOURS` regardless of activity.

## Roles and navigation
Mode (management / employee / developer) and menu entries derive from the permissions in `/auth/me`, never from role names. The server enforces every permission; the UI hides what you cannot use and shows "Not permitted" for direct URLs.

## Screens
Interactive: Dashboard, Orders (+detail, drawing review and PDF preview), Excel Import, Employees (archive/delete flow), Drawing Vault (browser, status, unmatched, aliases), Developer Console (Overview, Errors, API Explorer, Database, Network, Maintenance, Versions), My Work (employee), Inventory (add/consume), QR Labels, Help Centre, Settings.
Read-only tables from live API data: Departments, Sheet Management, Machines, Quality Control, Production Workflow board, Reports, Profitability, Storage, Audit Logs, Notifications (mark all read). Editing for these remains in the phone app / API in V4.0.

## Build and install
```
npm install && npm run build      # type-check + build + dist/version.json
copy dist\*  ->  Factory_Server\app\web\desktop\
```
Restart the server. Node.js is needed only on the build computer.

## Testing
`npm test` (15 unit tests) and `e2e/e2e_desktop.py` (18 Chromium scenarios) - see [Testing Guide](../06_Development/Testing_Guide.md).

## Accessibility and design
Dark theme by default with a light option; keyboard-reachable controls; labelled form fields; `role="alert"` errors; reduced-motion respected; responsive layout with a collapsible menu.

---
## V4.1 screens
New or rebuilt pages in `src/pages/`: `Departments`, `Roles`, `Notifications`, `Inventory`, `Sheets`, `Profitability`, `Machines`, `Quality`, `MyWork` (shared tasks), `DrawingVault`, plus `Audit` and `QrLabels` in `Lists.tsx`. Rules: hooks above early returns; one child per `Field`; add every new API path to `vite.config.ts` for the dev proxy; run `npx tsc --noEmit` before building.
