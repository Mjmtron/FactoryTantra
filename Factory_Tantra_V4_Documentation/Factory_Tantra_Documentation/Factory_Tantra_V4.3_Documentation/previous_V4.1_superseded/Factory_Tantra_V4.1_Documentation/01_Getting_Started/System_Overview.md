# System Overview

```
Factory server computer (Windows 11)                Clients
┌────────────────────────────────────────┐    ┌──────────────────────────────┐
│ FastAPI backend  (port 8000)           │◄───┤ Android app (Flutter), offline-capable
│  ├ REST API + WebSocket                │    │ Browser: owner / admin / employee / developer
│  ├ Desktop app (React build) /desktop/ │◄───┤ (Chrome or Edge, nothing to install)
│  ├ Developer APIs  /dev/*              │    └──────────────────────────────┘
│  ├ Help Centre content /help/*         │         ▲ reached through Tailscale (private network)
│  └ background tasks (drawing scan,     │
│    deadlines, retention)               │
│ PostgreSQL (localhost only)            │
│ storage/ (drawings, uploads, backups)  │
│ Ref PDF/ drawing library (local folder)│
│ Tailscale                              │
└────────────────────────────────────────┘
```
One backend and one PostgreSQL database serve Android and desktop, so a change on one appears on the other.

## People and roles
**Owner** (business overview, finance, audit), **Admin** (running production), **Employee** (doing the work), **Developer** (technical maintenance only; no finance, no order editing). Roles are data; the owner can create more. See [Permissions Matrix](../07_Reference/Permissions_Matrix.md).

## Main capabilities
Orders and parts from Excel; per-part routes with optional bending; task assignment and claiming; production updates (offline on the phone); order-based XP; inventory and sheet stock; material consumption; QR part labels and inspections; Drawing Vault with local-folder indexing; reports and owner analytics; storage guardian and verified backups; developer diagnostics; in-app help.

## What it deliberately does not do
No cloud service, no online update feed, no database restore button in the app, no SQL console, no public internet exposure.

Details: [Architecture](../04_Technical/Architecture.md).
