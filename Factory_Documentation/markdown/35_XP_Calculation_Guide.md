# XP Calculation Guide (V2.3)

There are two modes, chosen by the owner (`XP settings` screen or `PUT /xp/config {"mode": ...}`):

* **`legacy` (default)** - the V2.2 formula, unchanged: `XP = good pieces x complexity x quality x time bonus`.
* **`adaptive`** - the weighted engine below. It only affects NEW production. Past XP is never recalculated.

## Adaptive formula
```
XP         = effective good pieces x process complexity x multiplier
multiplier = multiplier_min + (multiplier_max - multiplier_min) x score          (default 0.5 .. 1.5)
score      = (w_quality x quality + w_complexity x complexity/5 + w_productivity x productivity
              + w_consistency x consistency + w_team x team) / 100
```
All five factors are 0..1, so XP cannot inflate: the multiplier is bounded.

| Factor | Default weight | How it is measured | When it cannot be measured |
|---|---|---|---|
| Quality | 40 | good / (good + rejected) in this update | 1.0 if nothing was produced |
| Task complexity | 25 | the process's complexity (1-5) / 5 | - |
| Productivity | 15 | standard minutes / net actual minutes, capped at 1 | neutral (0.7) |
| Consistency | 10 | last 30 days: 60 % quality + 40 % (1 - correction rate); needs 5+ updates | neutral (0.7) |
| Team contribution | 10 | 1.0 when the task has a manager-set contribution plan with 2+ people | neutral (0.7) |

**Productivity details.** Standard minutes = pieces x the process's `std_minutes_per_piece`. Actual minutes = time since this person's previous update on the same task (or the task start), capped at 240 minutes, **minus any downtime of the task's machine** in that period. If the result is under one minute or there is no baseline, the factor is "not measurable" and neutral. This is an approximation: a batch entered long after the work will look slower, which the 4-hour cap limits.

**Rework.** Pieces reworked earn only `rework_factor` (default 0.25) of normal XP, so repeating rework cannot be farmed.

**Worked example** (defaults, complexity 3, 10 good pieces, none rejected, nothing else measurable): factors = quality 1.0, complexity 0.6, others 0.7 -> score 0.795 -> multiplier 1.295 -> XP = 10 x 3 x 1.295 = **39** (rounded). With 5 rejected and 4 reworked pieces the same task gives **24**.

## The three XP states
| State | Meaning | Counts toward level? |
|---|---|---|
| Earned | From verified work | Yes |
| Pending | Waiting for a quality check (only if `require_verification` is on, adaptive mode) | No, until verified |
| Bonus | Achievements, admin activity XP, bonus XP from the owner/admin | Yes |

`POST /xp/verify/{log_id}` (permission `production.verify`) moves a log's pending XP to Earned. It is idempotent. `GET /xp/me` shows balances and every movement with its reason.

## Adjustments and corrections
* `POST /xp/adjust` (`xp.adjust`): reason (5+ characters) required, bucket `earned` or `bonus`, balance cannot go below zero, the owner does not earn XP, nobody can adjust their own XP (the owner excepted), always audited.
* Approved corrections book **only the difference** between the XP the original entry earned and what the corrected numbers would have earned, as a `reversal` row. External causes: reduction is skipped. Shared-task entries: XP is not changed automatically (a manager uses `/xp/adjust`).

## Shared tasks (team contribution)
A person with `skills.assess` calls `PUT /tasks/{id}/contributions` with shares that add up to 100. Every later production entry on that task splits its XP between those people (largest-remainder rounding: the parts always add up to the total). Replacing the plan marks the old one superseded; nothing is deleted.
