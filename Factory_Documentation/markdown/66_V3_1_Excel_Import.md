# 66. Excel import - bending recognition (V3.1)

| Cell | Meaning |
|---|---|
| Y, y, Yes, YES, 1, True (also real booleans / `1.0`, surrounding spaces) | bending required |
| N, No, 0, False | not required |
| **empty cell** | **not required** (new rule: this also applies to parts that already exist) |
| anything else (`maybe`) | unclear -> must be decided in the preview |

Headings recognised case-insensitively: Bending, Bend, Bending Required, Required Bending, Bend Required. If more than one column could be it, the preview lists them and asks - nothing is picked silently.
**No bending column:** the preview says so, `can_apply` stays false until you choose `bending_default` = `all` / `none` / `manual` (Flutter: three chips). The choice affects **new** parts only. The preview shows totals
(e.g. 50 parts, 18 required, 32 not) and each row can be corrected before importing. Parts without bending have the Bending step disabled (`requirement = not_required`): no task, not counted as work, next stage is available. Bending that has already started is never switched off (409).

**Behaviour change to confirm:** in V3.1 (first build) a blank cell on an existing part meant "leave unchanged". By your specification a blank cell now means "not required" - the preview shows it as a bending change so you can skip it.
