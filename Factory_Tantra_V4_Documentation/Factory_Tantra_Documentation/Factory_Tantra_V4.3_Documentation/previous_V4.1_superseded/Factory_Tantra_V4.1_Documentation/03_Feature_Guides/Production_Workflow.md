# Production Workflow

Routes, requirements, partial flow, whole-order updates, handover and order history. (Merges the former dynamic-workflow, order-flow and handover guides.)

## Routes
Every part has its **own route** of steps. Steps can be added, removed, enabled or disabled per part (history kept). Each step has a **requirement**: `required`, `not_required` or `skipped` (reason, who, when).
`PUT /components/{id}/workflow/steps/{step}/requirement` (needs `workflow.configure`). Skipping is **not work**: nothing is added to quantities, XP or performance; the next *required* step becomes the next stage. A step with recorded production can never be skipped (409).

## Strict or piecewise flow
Default is **strict**: a step waits until the previous required step is complete. With `config.flow = "piecewise"` on a process, the next step can work on exactly the pieces the previous one has finished. Going beyond the limit needs the authorised, recorded **override**. `GET /workspaces/handover/{component}` shows received / completed / available per step.

## Whole-order or part-by-part updates
A **stage** is one process of one order. Each process has a default update mode (`config.update_mode`): `whole_order` (Nesting, Laser Cutting, Dispatching) or `individual` (Bending, Buffing, Packaging, others). Both work everywhere.
`POST /orders/{id}/stages/{process}/update` (start / complete / hold / resume) supports a dry run and reports updated / skipped / failed. It touches only parts that really have the stage, never overwrites completed parts, skips parts on hold / blocked / in rework / with an unfinished previous stage, and uses a savepoint per part (`atomic: true` saves nothing if any part fails). Every part still gets its own immutable production-log row; the order gets one event, one grouped notification and one handover. `client_op_id` makes it idempotent.
*Desktop note: the stage-update screens are in the phone app and API; the desktop Workflow page is a read-only board.*

## Assigning work
Employees are assigned by supervisors, claim available work on the phone, or are assigned automatically (owner switch; per-employee preference and maximum active tasks). **Owners and developers are never assigned work.** For whole-order processes the active-task limit counts order stages, not parts.

## Handover and history
When the last eligible part of a stage completes, the engine finds each part's next *required* step (Bending is skipped for parts that do not need it), groups parts by next process and announces each group once (company, order, delivery date, previous operation, material/thickness, sheet sizes, drawings linked, previous remarks, pending issues). Recipients: the assigned employees, otherwise available, eligible employees with auto-assignment on and room for more work; if nobody qualifies supervisors get `handover_unstaffed`. `GET /orders/{id}/timeline` returns the readable history. Event keys make retries and offline replays idempotent.
Known edge: a stage that was completed and later receives a NEW part gets no second completion/handover event.

## Inspection
`POST /components/{id}/inspections` (passed / failed / rework_required, remarks, instructions) is append-only; the newest row is the status. Authorised: `inspection.record` or a job title eligible for a process named "Inspection". See [QR Labels](QR_Labels.md).
