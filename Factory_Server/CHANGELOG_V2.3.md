# V2.3 changes - Adaptive Workforce Intelligence (migrations 0009 and 0010, additive)

Update: **back up first**, replace the server files (keep `.env` and `storage/`), restart (the launcher runs `alembic upgrade head`). Guide 41 has the details and the rollback.

## Added
* **XP ledger** (`xp_transactions`, permanent rows via trigger): Earned / Pending / Bonus. Every XP path (production, admin activity XP, owner bonus XP, achievements, corrections, adjustments) goes through it. Opening balance rows keep everyone's existing XP.
* **Adaptive XP engine** (`app/services/xp_engine.py`), owner-configurable weights (quality 40, complexity 25, productivity 15, consistency 10, team 10), bounded multiplier, rework factor, optional quality verification (`POST /xp/verify/{log_id}`). The V2.2 formula remains the default (`xp_mode = legacy`).
* **Corrections** (`production_corrections`): request -> approve / decline; approval writes a new production log with the difference and an XP `reversal` row; external causes (machine, material, drawing) never reduce XP; `GET /production/my-entries`.
* **Anomaly flags** (`anomaly_records`): repeated identical update, high rejection, output spike, frequent corrections - record-only, reviewable.
* **Skills**: `skill_profiles`, `skill_assessments` (permanent), `training_records`, per-process requirements (`process_skill_requirements`), `assignment_overrides`; skill-gated manual assignment / auto-assign / claim; `GET /skills/recommendations`.
* **Shared tasks** (`task_contributions`): manager-set split of a task's XP.
* **Performance** (`GET /performance/...`): quality, productivity vs standard time (machine downtime excluded), consistency, per-process comparison; **achievements** (8 new), **leaderboards** (5 separate), **intelligence dashboard** (`GET /dashboard/intelligence`).
* Permissions: `production.correct`, `production.verify`, `xp.adjust`, `skills.assess` (admin + owner), `xp.configure` (owner only).

## Changed (additive)
* `POST /tasks/{id}/assign` accepts `override_reason` and may return `skill_check`. Server version 2.3.0.

## Tests
233 server tests (187 + 46 new), migration round trip on existing data, live Dart harnesses against this server (39 new + 41 + 47 existing).
