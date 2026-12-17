# Architecture

## Components
| Part | Technology | Notes |
|---|---|---|
| Backend | FastAPI, SQLAlchemy 2, Alembic, Uvicorn | one process by design (in-memory WebSocket hub) |
| Database | PostgreSQL 14+ (tested 16) | localhost only; append-only ledgers via triggers |
| Android | Flutter (Kotlin/Gradle wrapper) | offline queue (SQLite), sync engine, Tailscale for remote |
| Desktop | React 18, TypeScript, Vite, Tailwind, shadcn-pattern components, Recharts | built once, served by FastAPI at `/desktop/`; Node.js only on the build computer |
| Old Owner Console | static HTML/JS | still served at `/owner-console/` for compatibility |
| Help content | JSON in `app/help/content` | one library for both apps |
| Network | Tailscale | private tailnet; no port forwarding |

## Request path
Browser or phone -> (Tailscale) -> Uvicorn -> middleware (request ID, client version tracking, security headers, rate limit) -> router -> permission check (`require("...")`) -> service layer -> PostgreSQL. Unhandled errors and HTTP 5xx are recorded (redacted) in `error_events`.

## Background tasks (started in the app lifespan)
Drawing scan (every `DRAWING_SCAN_MINUTES`), deadline scan (hourly), retention/storage clean-up (hourly tick, weekly work). Their state is visible in Developer > Overview.

## Serving the desktop app
`app/web/desktop` holds the production build. `/desktop/assets/*` are static files; every other `/desktop/*` path returns `index.html` (client-side routing); real files such as `version.json` are served as they are; traversal outside the folder is refused. Responses carry a strict Content-Security-Policy (same-origin scripts only; `blob:` for the authenticated PDF preview).

## Security layers (summary)
Tailscale decides who can *reach* the server; the application login decides who may *do* anything. See [Authentication and Permissions](Authentication_and_Permissions.md).

## Version identifiers
Server `4.0.0` (`app/core/version.py`), desktop `4.0.0` (`dist/version.json`), schema head `0017`. The installed and previous versions are recorded at start-up (Developer > Versions).
