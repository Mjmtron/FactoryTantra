# Corrections and Error Handling Guide (V2.3)

## For employees
1. More menu -> **My entries / corrections**. Your recent entries are listed.
2. Tap the entry, enter what the numbers **should** be, tap what went wrong, pick a quick reason or type one, **Send correction**.
3. A manager approves or declines. Until then nothing changes. You can see the state on the entry (pending / approved / rejected) and any XP change in **My XP**.
4. If the cause was a machine, defective material or a drawing error, choose that: it **never reduces your XP**.

## For managers (permission `production.correct`)
More menu -> **Corrections & flags**. *Approve* applies the correction; *Decline* needs a reason. A manager's own request applies at once (still fully recorded).
What approval does: writes a NEW production log with the difference (the original is untouched), recalculates the task and order status, books the XP difference, notifies the employee, writes an audit record.
It is refused (409) if the correction would push the task below zero or above its target, or exceed what arrived from the previous step.

## Error classes
| Class | Treatment |
|---|---|
| forgotten_update, incorrect_quantity, wrong_material, duplicate_entry, incorrect_rejection, other | Normal correction workflow; XP follows the corrected numbers |
| machine_failure, material_defect, drawing_error | **External**: XP is never reduced; counted separately in performance |
Repeated quality defects surface as an "engineering review" suggestion on the dashboard (not a punishment). Suspected manipulation is handled by reviewing an anomaly flag; nothing is automatic.

## Anomaly flags (record-only)
| Flag | Raised when |
|---|---|
| repeated_identical | the same update is entered twice by the same person within 10 minutes |
| high_rejection | 10+ pieces in one update and more than 30 % rejected |
| output_spike | one update above 5x the person's recent average (20+ pieces, 5+ earlier updates) |
| frequent_corrections | 3+ corrections of someone's entries in 7 days (often a sign of unclear screens) |
Review with *Reviewed* (with a note) or *Dismiss*. Flags never block work and never change XP.

## What is NOT automatic (limits)
* Material/stock consumption is not reversed by a correction. The correction is marked `material_adjustment_needed` for a person to fix stock.
* Corrections of shared-task entries fix quantities but not XP (use `/xp/adjust`).
* Exact duplicates are caught by the existing offline `client_op_id`; a hand-typed identical entry is flagged, not blocked.
