# API Documentation

Also available interactively at `http://<server>:8000/docs` (Swagger UI) and as `diagrams/openapi.json`.


Generated from the running code (`python -m scripts.gen_docs`). Interactive Swagger UI: `http://<server>:8000/docs`, OpenAPI JSON: `/openapi.json`.

**Authentication:** `Authorization: Bearer <access_token>` from `POST /auth/login`. `*` marks required body fields. "Needs" lists the permission codes the caller must hold (all of them); roles are configurable, so check `GET /auth/me`.

## Error format

Errors are JSON `{"detail": ...}`. `detail` is a string, a list of validation problems (422), or an object `{"message", "errors": [...]}` for bulk operations.

| Code | Meaning |
|---|---|
| 400 | Bad request (e.g. wrong old password) |
| 401 | Missing/invalid/expired token or deactivated account |
| 403 | Authenticated but missing permission / not assigned to the task |
| 404 | Not found |
| 409 | Conflict with current state (insufficient stock, dependency not met, overproduction, duplicate name) |
| 413 / 415 | Upload too large / file type not allowed |
| 422 | Validation failed (nothing saved) |
| 423 | Account temporarily locked after repeated failed logins |
| 429 | Rate limit exceeded (login) |

## auth

### `POST /auth/change-password`
Needs: any signed-in user

Body (JSON): `old_password`*: string, `new_password`*: string

### `POST /auth/login`
Needs: public

Body (JSON): `username`*: string, `password`*: string, `device_name`: string

### `POST /auth/logout`
Needs: any signed-in user

### `GET /auth/me`
Needs: any signed-in user

### `POST /auth/refresh`
Needs: public

Body (JSON): `refresh_token`*: string

## users

### `GET /departments`
Needs: any signed-in user

### `POST /departments`
Needs: `system.configure`

Body (JSON): (free-form JSON)

### `GET /permissions`
Needs: `system.configure`

### `GET /roles`
Needs: `employees.read`

### `POST /roles`
Needs: `system.configure`

Body (JSON): `name`*: string, `rank`*: number, `permissions`: array

### `PUT /roles/{rid}/permissions`
Needs: `system.configure`

Parameters: `rid` (path, required)

Body (JSON): `permissions`*: array

### `GET /users`
Needs: `employees.read`

Parameters: `active` (query)

### `POST /users`
Needs: `employees.write`

Body (JSON): `username`*: string, `password`*: string, `full_name`*: string, `role`*: string, `department_id`: number, `workstation`: string, `phone`: string

### `PATCH /users/{uid}`
Needs: `employees.write`

Parameters: `uid` (path, required)

Body (JSON): `full_name`: string, `role`: string, `department_id`: number, `workstation`: string, `phone`: string, `password`: string

### `POST /users/{uid}/deactivate`
Needs: `users.deactivate`

Parameters: `uid` (path, required)

### `POST /users/{uid}/reactivate`
Needs: `users.deactivate`

Parameters: `uid` (path, required)

## catalog

### `GET /inventory-categories`
Needs: any signed-in user

### `POST /inventory-categories`
Needs: `system.configure`

Body (JSON): `name`*: string, `tracks_sheets`: boolean

### `GET /machines`
Needs: `machines.read`

### `POST /machines`
Needs: `machines.write`

Body (JSON): `name`*: string, `category`: string, `department_id`: number

### `GET /machines/{mid}/history`
Needs: `machines.read`

Parameters: `mid` (path, required)

### `POST /machines/{mid}/maintenance`
Needs: `machines.write`

Parameters: `mid` (path, required)

Body (JSON): `description`*: string

### `POST /machines/{mid}/report-fault`
Needs: `machines.report`

Parameters: `mid` (path, required)

Body (JSON): `reason`*: string

### `POST /machines/{mid}/status`
Needs: `machines.write`

Parameters: `mid` (path, required)

Body (JSON): `status`*: string, `reason`: string

### `GET /materials`
Needs: any signed-in user

### `POST /materials`
Needs: `system.configure`

Body (JSON): `name`*: string, `grade`: string, `density_g_cm3`: number

### `PATCH /materials/{mid}`
Needs: `system.configure`

Parameters: `mid` (path, required)

Body (JSON): `name`: string, `grade`: string, `density_g_cm3`: number, `is_active`: boolean

### `GET /processes`
Needs: any signed-in user

### `POST /processes`
Needs: `workflow.configure`

Body (JSON): `name`*: string, `default_sequence`: number, `is_optional`: boolean, `is_default`: boolean, `requires_machine`: boolean, `consumes_material`: boolean, `is_final`: boolean, `complexity`: number, `config`: object, `department_ids`: array

### `PUT /processes/order`
Needs: `workflow.configure`

Body (JSON): (free-form JSON)

### `PATCH /processes/{pid}`
Needs: `workflow.configure`

Parameters: `pid` (path, required)

Body (JSON): `name`: string, `default_sequence`: number, `is_enabled`: boolean, `is_optional`: boolean, `is_default`: boolean, `requires_machine`: boolean, `consumes_material`: boolean, `is_final`: boolean, `complexity`: number, `config`: object, `department_ids`: array

### `DELETE /processes/{pid}`
Needs: `workflow.configure`

Parameters: `pid` (path, required)

## inventory

### `GET /inventory`
Needs: `inventory.read`

Parameters: `category_id` (query), `material_id` (query), `low_stock` (query)

### `POST /inventory`
Needs: `inventory.write`

Body (JSON): `category_id`*: number, `name`*: string, `material_id`: number, `thickness_mm`: number, `length_mm`: number, `width_mm`: number, `unit`: string, `storage_location`: string, `min_stock`: number, `opening_quantity`: number, `opening_weight_kg`: number

### `GET /inventory/shortages`
Needs: `inventory.read`

### `GET /inventory/{item_id}`
Needs: `inventory.read`

Parameters: `item_id` (path, required)

### `PATCH /inventory/{item_id}`
Needs: `inventory.write`

Parameters: `item_id` (path, required)

Body (JSON): `name`: string, `unit`: string, `min_stock`: number

### `GET /inventory/{item_id}/history`
Needs: `inventory.read`

Parameters: `item_id` (path, required), `limit` (query)

### `POST /inventory/{item_id}/transactions`
Needs: `inventory.write`

Parameters: `item_id` (path, required)

Body (JSON): `kind`*: string, `quantity`*: number, `weight_kg`: number, `note`: string, `client_op_id`: string

### `POST /inventory/{item_id}/transfer`
Needs: `inventory.write`

Parameters: `item_id` (path, required)

Body (JSON): `to_location`*: string, `quantity`*: number, `note`: string, `client_op_id`: string

## orders

### `GET /companies`
Needs: `orders.read`

### `POST /companies`
Needs: `orders.write`

Body (JSON): `name`*: string, `contact_person`: string, `contact_details`: string, `address`: string, `notes`: string

### `PATCH /companies/{cid}`
Needs: `orders.write`

Parameters: `cid` (path, required)

Body (JSON): `name`: string, `contact_person`: string, `contact_details`: string, `address`: string, `notes`: string, `is_active`: boolean

### `GET /components`
Needs: `orders.read`

Parameters: `order_id` (query), `suborder_id` (query), `search` (query), `limit` (query), `offset` (query)

### `GET /components/{cid}`
Needs: `orders.read`

Parameters: `cid` (path, required)

### `PATCH /components/{cid}`
Needs: `orders.write`

Parameters: `cid` (path, required)

Body (JSON): `name`: string, `drawing_number`: string, `material_id`: number, `thickness_mm`: number, `length_mm`: number, `width_mm`: number, `required_qty`: number, `delivery_date`: string, `priority`: number

### `DELETE /components/{cid}`
Needs: `orders.write`

Parameters: `cid` (path, required)

### `GET /components/{cid}/workflow/history`
Needs: `orders.read`

Parameters: `cid` (path, required)

### `PUT /components/{cid}/workflow/order`
Needs: `workflow.configure`

Parameters: `cid` (path, required)

Body (JSON): `ordered_step_ids`*: array

### `POST /components/{cid}/workflow/steps`
Needs: `workflow.configure`

Parameters: `cid` (path, required)

Body (JSON): `process_id`*: number, `after_step_id`: number

### `DELETE /components/{cid}/workflow/steps/{step_id}`
Needs: `workflow.configure`

Parameters: `cid` (path, required), `step_id` (path, required)

### `PUT /components/{cid}/workflow/steps/{step_id}/enabled`
Needs: `workflow.configure`

Parameters: `cid` (path, required), `step_id` (path, required)

Body (JSON): `enabled`*: boolean

### `POST /components/{cid}/workflow/steps/{step_id}/override`
Needs: `workflow.override`

Parameters: `cid` (path, required), `step_id` (path, required)

Body (JSON): `reason`*: string

### `GET /orders`
Needs: `orders.read`

Parameters: `company_id` (query), `status` (query), `search` (query), `limit` (query), `offset` (query)

### `POST /orders`
Needs: `orders.write`

Body (JSON): `order_number`*: string, `company_id`*: number, `received_date`: string, `expected_delivery`: string, `priority`: number, `category`: string, `description`: string

### `GET /orders/{oid}`
Needs: `orders.read`

Parameters: `oid` (path, required)

### `PATCH /orders/{oid}`
Needs: `orders.write`

Parameters: `oid` (path, required)

Body (JSON): `expected_delivery`: string, `priority`: number, `category`: string, `description`: string, `status`: string

### `POST /orders/{oid}/duplicate`
Needs: `orders.write`

Parameters: `oid` (path, required)

Body (JSON): `new_order_number`*: string, `company_id`: number, `expected_delivery`: string, `received_date`: string, `quantity_multiplier`: number, `quantity_overrides`: object, `date_shift_days`: number, `include_workflow`: boolean

### `POST /orders/{oid}/reserve-material`
Needs: `orders.write`, `inventory.write`

Parameters: `oid` (path, required)

Body (JSON): `utilization`: number, `dry_run`: boolean

### `POST /orders/{oid}/suborders`
Needs: `orders.write`

Parameters: `oid` (path, required)

Body (JSON): `suborder_number`*: string, `delivery_date`: string, `priority`: number, `description`: string

### `PATCH /suborders/{sid}`
Needs: `orders.write`

Parameters: `sid` (path, required)

Body (JSON): `delivery_date`: string, `priority`: number, `description`: string

### `POST /suborders/{sid}/components`
Needs: `orders.write`

Parameters: `sid` (path, required)

Body (JSON): `name`*: string, `drawing_number`: string, `material_id`: number, `thickness_mm`: number, `length_mm`: number, `width_mm`: number, `required_qty`*: number, `delivery_date`: string, `priority`: number, `process_ids`: array

## production

### `POST /sync/batch`
Needs: any signed-in user

Body (JSON): `ops`*: array

### `GET /sync/notifications`
Needs: any signed-in user

Parameters: `since_id` (query)

### `GET /tasks`
Needs: `tasks.assign`

Parameters: `assigned_user_id` (query), `process_id` (query), `status` (query), `order_id` (query), `unassigned` (query), `limit` (query), `offset` (query)

### `POST /tasks/bulk-progress`
Needs: any signed-in user

Body (JSON): `items`*: array, `atomic`: boolean

### `GET /tasks/mine`
Needs: any signed-in user

Parameters: `include_done` (query)

### `POST /tasks/{tid}/assign`
Needs: any signed-in user

Parameters: `tid` (path, required)

Body (JSON): `assignee_id`: number, `machine_id`: number

### `POST /tasks/{tid}/block`
Needs: any signed-in user

Parameters: `tid` (path, required)

Body (JSON): `blocked`: boolean, `reason`: string

### `POST /tasks/{tid}/complete`
Needs: any signed-in user

Parameters: `tid` (path, required)

### `POST /tasks/{tid}/hold`
Needs: any signed-in user

Parameters: `tid` (path, required)

Body (JSON): `on`: boolean, `reason`: string

### `GET /tasks/{tid}/logs`
Needs: `orders.read`

Parameters: `tid` (path, required)

### `POST /tasks/{tid}/progress`
Needs: any signed-in user

Parameters: `tid` (path, required)

Body (JSON): `completed`: number, `rejected`: number, `rework`: number, `rejection_mode`: string, `note`: string, `machine_id`: number, `override_overproduction`: boolean, `client_op_id`: string

### `POST /tasks/{tid}/report-issue`
Needs: any signed-in user

Parameters: `tid` (path, required)

Body (JSON): `kind`: string, `description`*: string

### `POST /tasks/{tid}/start`
Needs: any signed-in user

Parameters: `tid` (path, required)

## notifications

### `GET /notifications`
Needs: any signed-in user

Parameters: `unread_only` (query), `limit` (query)

### `POST /notifications/read-all`
Needs: any signed-in user

### `POST /notifications/send`
Needs: `notifications.send`

Body (JSON): `title`*: string, `body`: string, `user_ids`: array, `role`: string, `department_id`: number, `kind`: string

### `POST /notifications/{nid}/read`
Needs: any signed-in user

Parameters: `nid` (path, required)

## dashboard

### `GET /dashboard/owner`
Needs: `dashboard.owner`

### `GET /dashboard/progress`
Needs: `dashboard.owner`

Parameters: `by` (query, required), `order_id` (query)

### `GET /leaderboard`
Needs: any signed-in user

Parameters: `period` (query), `scope` (query)

### `GET /me/stats`
Needs: any signed-in user

## files

### `POST /attachments`
Needs: `orders.read`

Body (multipart/form-data): `owner_type`*: string, `owner_id`*: number, `file`*: string

### `GET /attachments`
Needs: `orders.read`

Parameters: `owner_type` (query, required), `owner_id` (query, required)

### `DELETE /attachments/{aid}`
Needs: `orders.write`

Parameters: `aid` (path, required)

### `GET /attachments/{aid}/download`
Needs: `orders.read`

Parameters: `aid` (path, required)

## imports

### `POST /import/orders`
Needs: `orders.import`, `orders.write`

Body (multipart/form-data): `file`*: string, `dry_run`: boolean, `create_missing_companies`: boolean

### `GET /import/template`
Needs: `orders.import`

## reports

### `GET /reports`
Needs: `reports.read`

### `GET /reports/{kind}`
Needs: `reports.read`

Parameters: `kind` (path, required), `format` (query), `date_from` (query), `date_to` (query), `company_id` (query), `department_id` (query)

## system

### `GET /health`
Needs: public

## WebSocket

`GET /ws?token=<access_token>` (upgrade to WebSocket). Server pushes JSON `{"event": name, "payload": {...}}`. Send the text `ping` to receive `pong` (keep-alive). Invalid/deactivated tokens are closed with code 4401.

| Event | Sent to | Payload |
|---|---|---|
| `production.updated` | `orders.read` | step_id, component_id, completed, pending, status |
| `task.changed` | `orders.read` | step_id, status |
| `order.created` / `order.updated` | `orders.read` | order_id |
| `order.status` | `orders.read` | order_id, status |
| `workflow.changed` | `orders.read` | component_id |
| `inventory.changed` | `inventory.read` | item_id, quantity, reserved, kind |
| `machine.changed` | `machines.read` | machine_id, status |
| `notification` | target users | kind, title, body (+ ids) |
| `session.revoked` | that user | user_id |

Events are queued during a request and sent only **after the database commit succeeds**, so a rolled-back change is never broadcast. After any reconnect call `GET /sync/notifications?since_id=<last id>` to fetch what was missed.

## Example requests

```bash
# login
curl -X POST http://SERVER:8000/auth/login -H 'Content-Type: application/json' \
     -d '{"username":"owner","password":"...","device_name":"curl"}'

# record 5 finished pieces on task 12 (idempotent with client_op_id)
curl -X POST http://SERVER:8000/tasks/12/progress -H "Authorization: Bearer $TOKEN" \
     -H 'Content-Type: application/json' -d '{"completed":5,"client_op_id":"phone1-0001"}'

# remove 2 sheets from stock
curl -X POST http://SERVER:8000/inventory/3/transactions -H "Authorization: Bearer $TOKEN" \
     -H 'Content-Type: application/json' -d '{"kind":"remove","quantity":2,"note":"scrap rack"}'
```