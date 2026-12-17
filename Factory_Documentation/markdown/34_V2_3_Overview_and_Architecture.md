# V2.3 Overview and Architecture - Adaptive Workforce Intelligence

V2.3 upgrades V2.2 in place. **Nothing was removed and no existing table was changed**: two additive migrations (0009, 0010) add new tables, and the V2.2 XP formula stays the default.

## What was added
| Area | What it does | Where (server) |
|---|---|---|
| XP ledger | Every XP change is a new, permanent row. Earned / Pending / Bonus balances are sums. | `app/models/awi.py` (`XpTransaction`), `app/services/xp_ledger.py` |
| Adaptive XP engine | Weighted formula (quality, complexity, productivity, consistency, team) with bounded multiplier | `app/services/xp_engine.py` (pure functions) |
| Corrections | Request -> approve -> reversal log + XP difference. Originals are never edited. | `app/services/corrections.py`, `app/api/awi.py` |
| Anomaly flags | Unusual updates are recorded for a human to review. They never block work or touch XP. | `app/services/anomaly.py` |
| Skills | Rating per employee per process, assessments, training, per-process skill requirements | `app/services/skills.py`, `app/api/skills.py` |
| Skill-aware assignment | Restricted work cannot go to an unqualified person without a recorded manager reason | `app/services/assignment.py`, `skills.check_assignment` |
| Shared tasks | A manager splits one task's XP between contributors (adds up to 100 %) | `skills.set_contributions`, `xp_ledger.record_award(split=...)` |
| Performance | Quality, productivity vs standard time (downtime excluded), consistency, per-process comparison | `app/services/performance.py` |
| Achievements and boards | 8 new badges, 5 separate positive-only leaderboards | `performance.evaluate_achievements`, `performance.leaderboards` |
| Intelligence dashboard | Measured facts and generated suggestions, kept apart | `app/services/intelligence.py`, `GET /dashboard/intelligence` |
| App screens | My XP, My entries / corrections, Skills, Performance, Achievements, Corrections and flags, Factory intelligence, XP settings | `lib/features/awi/` |

## Architecture
Unchanged: Flutter app -> HTTPS/HTTP over the factory Wi-Fi or VPN -> FastAPI -> PostgreSQL on the factory computer. No cloud, no subscription.
The new modules sit inside the server and are called from the existing production path:

```
POST /tasks/{id}/progress  (existing)
   -> validate + update task quantities          (existing, unchanged)
   -> xp_ledger.compute_for_update               legacy formula OR adaptive engine (setting xp_mode)
   -> ProductionLog written (immutable)          (existing)
   -> xp_ledger.record_award                     ledger row(s); split between contributors if a plan exists
   -> skills.record_production                   skill profile feed (quality + complexity, never XP)
   -> anomaly.check_update                       record-only flags
```
Diagrams: `diagrams/architecture.png` and `diagrams/er_diagram.png` are regenerated from the code (`python -m scripts.gen_docs`).

## Design rules that the code enforces (and tests check)
1. **No destructive edits.** `xp_transactions` and `skill_assessments` have database triggers that refuse UPDATE and DELETE. Production logs were already immutable.
2. **No silent XP loss.** Reductions are `reversal` / `adjustment` rows with a reason and an actor; the balance can never go below zero.
3. **External causes are not punished.** Corrections classed `machine_failure`, `material_defect` or `drawing_error` never reduce XP.
4. **Missing data is neutral, not a penalty.** If productivity or consistency cannot be measured, the engine uses a neutral value (default 0.7).
5. **XP is not competence.** Skill ratings come from verified quality, assessments and training. Production alone cannot lift a rating above 70.
6. **Flags are questions.** Anomaly records are reviewed (`reviewed` / `dismissed`); nothing is automatic.
7. **Privacy.** Employees see their own XP, skills, performance and training. Managers need `skills.assess`, `reports.read` or `production.correct`. Leaderboards show top entries only.
