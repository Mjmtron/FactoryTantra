# Server Health

## Quick check from anywhere
`http://<server>:8000/status` (no login) answers `{"backend":"ok","database":"ok","version":"4.0.0"}`. If the database is down it says `unavailable` while the backend still answers: useful from a phone when you cannot sign in. `/health` is the older simple check.

## Developer Console (needs a developer account)
- **Overview:** backend and PostgreSQL status, CPU, memory, disk, server uptime, last good health check, background tasks (drawing scan, deadline scan, retention: runs, failures, last error). Values come from the server itself (psutil, PostgreSQL), nothing is simulated.
- **Emergency diagnostics:** findings with a recommendation: PostgreSQL unavailable, disk >= warning/95 %, memory/CPU high, failing background tasks, schema behind, no valid backup or backup too old, error burst (20+/hour), Tailscale disconnected (only when verifiable), drawing folder unreachable.
- **Error Centre:** unhandled errors, HTTP 5xx, database errors, background failures with time, category, request ID, redacted traceback. A user who reports a failure can quote the request ID from the error message.
- **Database:** size, tables and row counts, migration history, integrity checks (index validity, constraints, schema at head, quantity sanity, unique usernames).
- **Network:** Tailscale state from the server's Tailscale client, or *unknown* with the reason.
- **Maintenance:** health/integrity checks, backup, backup history, drawing scanner state, service log (redacted), restart (needs `ALLOW_SERVICE_RESTART=true` and the installed service).

## Scripts
`server_status.ps1` and `health_check.ps1` (see [Windows Service Management](../04_Technical/Windows_Service_Management.md)) report service state and probe `/status`.

## What to watch
Disk below 85 % (`SG_WARN_DISK_PCT`), a valid backup younger than 48 h, no failing background task, Tailscale connected, errors per hour near zero.
