# 68. Order-based XP (V3.1)

**Principle:** XP belongs to a company order and to a verified milestone. It is never a function of how many parts or pieces were touched.

* Milestone = one (order, process) **stage is complete**: every eligible part has finished that process.
* `xp_mode` defaults to **`order`**. `legacy` (V2.2 per-piece) and `adaptive` remain selectable (`PUT /xp/mode`) and are still tested.
  In `order` mode individual part updates write production logs with 0 XP; piece-count achievements (first update, 100 pieces) pay nothing; the 5-day streak achievement (consistency) still does.

## Formula (all values configurable: `GET/PUT /xp/order-config`, permission `xp.configure`)
```
pool   = base x complexity x size_factor x quality x on_time
size   = 1 + min(size_cap - 1, size_log_weight x log10(parts))      # parts = eligible parts of the stage, NOT pieces
quality= good / (good + rejected) over the stage's production logs
on_time= on_time_bonus if the order is not past its delivery date, else 1
```
Defaults: `base 6`, `size_log_weight 0.5`, `size_cap 2.0`, `on_time_bonus 1.1`, `daily_cap 120`, `min_pieces_share_pct 0`.

| Order | Stage (complexity 2) | Pool |
|---|---|---|
| 1 part | size 1.00 | 13 |
| 5 parts | size 1.35 | 18 |
| 10 parts | size 1.50 | 20 |
| 100 parts | size 2.00 (cap) | 26 |

A 100-part order is worth about **twice** a 1-part order, not 100 times.

## Who gets what
The pool is split between the people who logged finished pieces on the stage, **in proportion to their pieces** (largest remainder, so the shares add up exactly).
Someone who only received a notification or opened the task has no production log and earns nothing. The owner never earns XP. A per-employee `daily_cap` limits
order XP per day. Each share is one ledger row (`xp_transactions.idempotency_key = ordxp:<order>:<process>:<user>`); `order_xp_awards` records pieces, share %, factors and
whether the daily cap reduced it (`GET /orders/{id}/xp`).

## Paid once
`order_events.event_key = xp:<order>:<process>` and the unique `(order, process, user)` row make the payment happen at most once. Re-opening and re-completing a stage,
rework, repeated or replayed updates, and extra contributors after the first payment cannot pay again. Cancelled / removed orders pay nothing. Historic ledger rows are untouched (append-only).

## Slow progression
Levels still follow the existing curve (level 2 = 100 XP). At about 18 XP per stage an employee needs roughly 6 order stages for level 2 (100 XP), 22 for level 3 (400 XP) and 50 for level 4 (900 XP).
Tune `base` and `daily_cap` for your factory; there is no per-part multiplier anywhere.
