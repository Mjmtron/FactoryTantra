# Skill Progression Guide (V2.3)

Each employee has a **rating 0-100 per manufacturing process**, shown as a level:

| Rating | Level |
|---|---|
| 0-19 | Beginner |
| 20-39 | Developing |
| 40-59 | Intermediate |
| 60-79 | Advanced |
| 80-100 | Expert |

## What moves a rating
1. **Verified work.** Each production update nudges the rating toward `100 x first-pass quality` (rework counts against first-pass). The step is `0.03 + 0.01 x complexity`, scaled down for tiny batches (under 5 pieces). Quality drops pull the rating down too.
2. **Assessments** (`POST /skills/assessments`, permission `skills.assess`). Score 0-100, kind `practical` or `supervisor`. The new rating blends the score with the old one (80 % score when fewer than 5 work updates exist, otherwise 60 %). Assessments are permanent records (a database trigger refuses edits). Nobody can assess themselves.
3. **Completed training** adds a small bump (+3).

**Cap:** production and training alone cannot raise a rating above **70**. Going higher needs at least one assessment, so XP or output volume can never make someone an "Expert".
**Evidence:** a skill shows "not enough data" until it has 5 work updates or an assessment.

## Skill requirements per process
`PUT /skills/requirements/{process_id}` (permission `workflow.configure`) with `min_rating` and `restricted`:
* No requirement = V2.2 behaviour.
* **Soft** (`restricted: false`): managers get a warning when assigning below the bar; auto-assign prefers people closer to it.
* **Restricted** (`restricted: true`): auto-assign never picks an unqualified person; self-claiming is refused; a manager can still assign but must send `override_reason` (5+ characters), which is stored (`GET /skills/overrides`) and audited.

## Training and recommendations
`POST /training` records planned/completed training (with optional trainer); `GET /training/users/{id}` is the history. `GET /skills/recommendations` lists system-generated suggestions, each with its evidence: **needs training** (5+ updates, rating under 30, recent quality under 70 %), **ready for advanced work** (rating 75+ and assessed), **refresher** (rating 40+, no activity for 90 days), **insufficient data**. These are suggestions, not facts.
