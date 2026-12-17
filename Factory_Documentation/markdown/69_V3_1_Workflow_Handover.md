# 69. Automatic workflow handover and order history (V3.1)

A **stage** is one process of one order. Events:
1. first work on the stage -> history line "Nesting started - Employee A" (+ remarks)
2. a part completes -> one grouped progress notice "15/20 eligible parts completed" (supervisors), updated in place
3. the last eligible part completes -> "stage_completed" event, ONE completion notice, order-based XP, **handover**

## Handover
For every part the engine finds the next **required** step (Bending is skipped for parts that do not need it, so a part goes Laser Cutting -> Buffing). Parts are grouped by next process
and each group is announced once:

`ABC INDUSTRIES - NEW ORDER READY FOR LASER CUTTING` with company, order, delivery date, previous operation (started / completed times, completed by), material and thickness
(with part counts), sheet sizes, drawing numbers and how many are linked, **previous remarks**, and pending issues (rework, rejected, on hold).

Recipients: the employees the next steps are assigned to; if none, the eligible employees (job title / default task / department) who are **available** (not on leave), have **automatic assignment on**, and are
below **maximum active tasks**. If the owner's automatic-assignment switch is on, the whole next stage is first given to ONE employee by the existing planner. If nobody qualifies, supervisors get
`handover_unstaffed`. Handover only informs; it never makes anybody eligible and never bypasses a dependency. The default stays *strict* (a part's next step needs its previous required step complete).

## Order history
`GET /orders/{id}/timeline` returns chronological lines, e.g. `Nesting started - Employee A`, `Nesting completed for entire order - Employee A (5 updated, 0 skipped, 0 failed)`,
`Order handed over to Laser Cutting`, `Inspection of A001: inspection passed - Inspector`. Per-part exceptions stay in `production_logs` / `workflow_history`.

## Idempotency
Event keys `stagestart:`, `stagedone:`, `handover:`, `xp:` and per-user notification keys guarantee that retries, offline replays and re-completions never duplicate events, notices or XP.
Known edge: an order whose stage was completed and later receives a NEW part gets no second completion/handover event for that stage.
