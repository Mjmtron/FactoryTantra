# Administrator guide - what is new in V3

Permissions: `drawings.manage` and `storage.manage` are given to the admin role once, on first start of V3 (the owner always has everything).
Finance permissions are owner-only.

## Drawings (guide 53)
1. Put the PDF drawings in folders on the server (any layout, e.g. `D:\Factory\CustomerA\Order101\Bracket.pdf`).
2. **Register the folder:** `POST /drawings/folders {"path": "D:\\Factory"}` (Swagger UI at `/docs`). Then **scan**: `POST /drawings/scan`.
3. **Match an order:** `GET /drawings/orders/{order_id}/suggestions` shows, for every component: *linked*, *unique match*,
   *choose* (several different files) or *no drawing found*. `POST /drawings/orders/{id}/link-unique` links only the unique ones;
   you choose the rest with `POST /drawings/links`.
4. **Confirm metadata** the vault guessed (`PATCH /drawings/{id}/metadata`).

## Workflow (guide 56)
`PUT /components/{id}/workflow/steps/{step}/requirement` with `required`, `not_required` or `skipped` (a reason is mandatory for
`skipped`). Set a process to *piecewise* handover with `PATCH /processes/{id}` and `{"config": {"flow": "piecewise"}}`.

## Roles / workspaces (guides 43-48)
Give each job title its processes (existing Job Titles screen/API). Give an employee **extra** job titles with
`PUT /workspaces/users/{user_id}/titles {"job_title_ids": [..]}`. Move a process to another workspace with `PUT /workspaces/processes/{id}`.

## Storage (guides 57-58) and archiving
`GET /storage/dashboard`, `POST /storage/cleanup` (preview by default), backups: `GET /storage/backups`, mirror and verify.
Archive old completed orders with `POST /storage/orders/{id}/archive` (reversible; hidden from the default order list, still found
with `?archived=all`).

Note: the V3 admin screens exist as **API + the desktop console**; the Flutter admin screens for the vault and storage are not written yet.
