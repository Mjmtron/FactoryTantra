# Backend API

The complete, generated list is [API Reference](../07_Reference/API_Reference.md) (309 operations). The running server also serves interactive docs at `/docs`.

## Conventions
- JSON over HTTPS/HTTP; authentication `Authorization: Bearer <access token>`; browsers use the cookie flow of `/auth/web/*`.
- Errors: `{"detail": "..."}` with 401 (not signed in), 403 (permission), 404, 409 (conflict, with a reason), 422 (validation), 423 (locked), 429 (rate limit), 500 (`{"detail": "Internal server error", "request_id": "..."}`).
- Every response has `X-Request-ID`; clients may send `X-Client-Platform` / `X-Client-Version` (shown in Developer > Versions).
- Idempotency: write endpoints used offline accept `client_op_id`; replays return the first result.
- Compatibility: V3.1 contracts are preserved; V4.0 only adds endpoints and fields (exception: `GET /users` no longer lists archived accounts unless `?status=` says so).

## New in V4.0
| Area | Endpoints |
|---|---|
| Developer (`dev.*`) | `GET /dev/health`, `/dev/versions`, `/dev/errors`, `/dev/errors/{id}`, `/dev/routes`, `POST /dev/api-probe`, `GET /dev/database`, `/dev/database/integrity`, `/dev/network`, `/dev/diagnostics`; `POST /dev/maintenance/health-check|integrity-check|backup|verify-backup|restart-service`; `GET /dev/maintenance/backups|drawing-scanner|logs|updates` |
| Public | `GET /status` (backend ok, database ok/unavailable, version; no secrets) |
| Employees | `GET /users?status=`, `POST /users/{id}/archive|unarchive`, `GET /users/{id}/deletion-check` |
| Drawings | `GET /drawings/browse`, `/drawings/aliases` (CRUD), `/drawings/library/status|names|unmatched` |
| Help | `GET /help/guides`, `/help/guides/{id}`, `/help/tutorials`, `/help/tutorials/{id}` |

## Developer API rules
Technical permissions only; real data only; no SQL execution, no environment variables, no secrets, no server paths; the API probe is GET-only and executed as the calling developer; dangerous operations need a confirmation word and a reason and are audited. See [Developer Guide](../02_User_Guides/Developer_Guide.md).

---
## V4.1 endpoints (full list: [API Reference](../07_Reference/API_Reference.md), generated from the code)
Shared work: `POST /tasks/{id}/join`, `POST /tasks/{id}/share`, `GET /tasks/{id}/participants`, `GET /tasks/{id}/colleagues`, `GET /tasks/department`; `/tasks/{id}/logs` readable by participants. XP: `GET /xp/pending`. Departments: `GET /departments/{id}`, `PUT /departments/{id}/processes`, `PUT /departments/{id}/members`, `DELETE /departments/{id}/members/{uid}`, `DELETE /departments/{id}?reassign_to=`. Audit: `GET /audit/search`, `/audit/categories`. Notifications: `POST /notifications/{id}/unread`, `POST /notifications/bulk`, filters. Inventory: `POST /inventory/{id}/adjust`. Machines: `PATCH /machines/{id}`. Drawing library status now includes `config`.
