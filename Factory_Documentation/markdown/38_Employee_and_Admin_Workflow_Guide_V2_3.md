# Employee and Admin Workflow Guide (V2.3)

## Employee - daily use
| I want to... | Do this |
|---|---|
| Update production | Update tab (unchanged from V2.2; works offline and syncs) |
| See where my XP came from | More -> **My XP**: Earned / Pending / Bonus, every movement with its reason |
| Fix a wrong entry | More -> **My entries / corrections** -> tap the entry (see guide 37) |
| See my skills | More -> **My skills**: rating and level per process, whether it is assessment-verified, training history |
| See my performance | More -> **My performance**: quality, vs standard time, consistency, rework, corrections; 7/30/90 days |
| See badges and boards | More -> **Achievements**: my badges; separate leaderboards |
Only you (and managers with the right permission) can see your records. Reporting a machine / material / drawing problem never costs XP. The owner account does not earn XP.

## Admin / owner - routine
1. **Corrections & flags** (needs `production.correct`): approve or decline corrections; review flags.
2. **Verify quality** (needs `production.verify`): only matters if "New XP waits for quality verification" is on: `POST /xp/verify/{log_id}`.
3. **Assess skills** (needs `skills.assess`): open a person's skills, tap **Assess**, choose process, kind and score. Record training with `POST /training` (API; no screen yet).
4. **Shared tasks**: `PUT /tasks/{id}/contributions` (API; no screen yet) with shares adding up to 100.
5. **Skill requirements**: `PUT /skills/requirements/{process_id}` (API; needs `workflow.configure`).
6. **Badges**: Achievements -> "Check who has earned new badges" (needs `xp.adjust`); manual badges (Problem Solver, Process Improvement) with `POST /achievements/award`.
7. **Factory intelligence** (needs `dashboard.owner`): measured facts first, then suggestions with their evidence.
8. **XP settings** (owner only, `xp.configure`): mode, weights (must total 100), quality-check switch, rework factor.

Manager override of an automatic assignment: send `override_reason` with `POST /tasks/{id}/assign`; it is stored and visible at `GET /skills/overrides`.

## Fairness checklist for managers
* Do not use XP as the basis for pay, promotion or discipline. Use the performance record and compare people **within the same process**.
* A flag is a question, not a finding. Look at the evidence, ask the person, then mark it reviewed.
* Corrections caused by machines, material or drawings are external: do not hold them against the employee.
* "n/a" means not measurable. It is not a zero.

## Permissions added in V2.3
| Permission | Default holder | Purpose |
|---|---|---|
| `production.correct` | admin, owner | Approve corrections; review flags |
| `production.verify` | admin, owner | Release pending XP |
| `xp.adjust` | admin, owner | Manual XP adjustment, achievements |
| `xp.configure` | **owner only** | XP mode, weights and rules |
| `skills.assess` | admin, owner | Assess, training, contributions, recommendations |
Existing installations receive these once at the first start (admin gets all but `xp.configure`). Roles remain editable by the owner.
