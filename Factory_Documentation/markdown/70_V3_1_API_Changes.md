# 70. API changes in V3.1 (server 3.1.1)

| Method & path | Permission | Purpose |
|---|---|---|
| GET `/orders/board?status=active|completed|all&q=` | orders.read | one card per order with stages |
| GET `/workspace/orders` | orders.read | assigned to me / ready for me / my department |
| GET `/orders/{id}/overview?process_id=` | orders.read | order, stages, parts (+ stage status of each part, inspection status) |
| GET `/orders/{id}/timeline` | orders.read | readable order history |
| POST `/orders/{id}/stages/{process}/update` | production.update_own / _any | `{action, part_ids?, note, machine_id?, client_op_id?, atomic?, dry_run?}` |
| POST `/orders/{id}/labels` , POST `/orders/{id}/labels/pdf` | labels.print or orders.write | create/reuse labels; PDF download (headers `X-Label-Count`, `X-Pages`, `X-Labels-Per-Page`) |
| POST/GET `/components/{id}/inspections`, POST `/labels/{token}/inspections` | inspection.record or Inspection process / orders.read | inspections |
| GET `/scan?code=` | orders.read | now also `TANTRA:L:` labels; returns delivery date, part, inspection, history |
| GET/PUT `/xp/order-config`, GET `/orders/{id}/xp` | xp.configure / orders.read | order XP formula and awards |
| POST/PATCH `/drawings/folders`, POST `/drawings/folders/{id}/verify`, GET `/drawings/folders/policy`, GET `/drawings/orders/{id}/availability` | drawings.manage (availability: orders.read) | folder registration |
| POST `/excel/preview` | unchanged | option `bending_default` = all|none|manual; summary.bending adds `no_column`, `needs_default_choice`, `default_options` |

Behaviour changes: `xp_mode` default `order`; per-step `task_completed` notices replaced by grouped stage notices; the "maximum active tasks" limit and employee workload count order stages (not parts) for whole-order processes.
The full generated reference is `diagrams/API_Reference.md` (regenerate with `python -m scripts.gen_docs docs/generated`).
