# Dynamic workflow

Every component has its **own route** (its steps). Steps can be added, removed, enabled or disabled per component (existing
V2.1 feature, history kept). V3 adds an explicit **requirement** to each step:

| State (from the spec) | In Factory Tantra |
|---|---|
| Required | `requirement = required` |
| Not required | `requirement = not_required` (never needed for this part) |
| Explicitly skipped with a reason | `requirement = skipped` + mandatory reason, who and when |
| Pending / In progress / Completed / On hold / Cancelled | the existing step **status** (unchanged) |

`PUT /components/{id}/workflow/steps/{step}/requirement {"requirement": "...", "reason": "..."}` (permission `workflow.configure`).
* Skipping or "not required" is **not work**: nothing is added to quantities, XP or performance; the next required step becomes the
  next stage automatically (tested: skipping Programming makes Laser Cutting wait for Nesting).
* A step with recorded production (completed, rejected or rework quantity) can **never** be skipped (409).
* Setting it back to `required` re-enables it. Every change is in the component's workflow history and the audit log.

## Partial quantities
Per process, `config.flow = "piecewise"` lets the next step work on exactly the pieces the previous **required** step has finished
(laser done 100, bender takes 60, the other 40 stay pending). Without it (default, unchanged from V2.3) a step waits until the
previous one is complete. Going beyond the limit needs the existing authorised **override**, which is recorded.
`GET /workspaces/handover/{component}` shows, per step: received, completed, available now, and the skipped steps.
**Decision for you:** the default was left strict so nothing changes silently; set Bending, Buffing and Packaging to piecewise
if that matches how the factory works.

**Not implemented:** configuring dependencies other than "previous required step", per-step inspection requirements.
