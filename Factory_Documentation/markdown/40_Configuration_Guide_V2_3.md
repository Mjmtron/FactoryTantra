# Configuration Guide (V2.3)

## Change without touching source code
| What | How | Who |
|---|---|---|
| XP mode (legacy / adaptive) | App: More -> XP settings. API: `PUT /xp/config {"mode":"adaptive"}` | owner |
| XP weights (quality, complexity, productivity, consistency, team) - must add up to 100 | XP settings, or `PUT /xp/config {"weights": {"quality": 30, "complexity": 35}}` (unspecified weights keep their value; total is checked) | owner |
| Multiplier range, neutral factor, rework factor, max complexity, quality-check requirement | `PUT /xp/config` with `multiplier_min`, `multiplier_max`, `neutral_factor`, `rework_factor`, `max_complexity`, `require_verification` | owner |
| Complexity of a process (1-10) and its standard minutes per piece | Manufacturing stages screen, or `PATCH /processes/{id}` with `complexity`, `std_minutes_per_piece` | `workflow.configure` |
| Skill requirement of a process (minimum rating, restricted yes/no) | `PUT /skills/requirements/{process_id}` | `workflow.configure` |
| Roles and permissions | Existing role editor | owner |
`GET /xp/config` returns the active values and the defaults. Defaults: weights 40/25/15/10/10, multiplier 0.5-1.5, neutral 0.7, rework factor 0.25, verification off, max complexity 5. Invalid values are refused with an explanation (nothing is saved); a damaged stored setting falls back to the defaults so production updates never stop. Every change is written to the audit log (`xp.config`, `xp.mode`, `skill.requirement`).
Stored in `app_settings`: `xp_config` (JSON), `xp_mode`; one-time markers `grants_v6`, `grants_v7`.

## Constants in source (change = edit code and restart)
| File | Constant | Default | Meaning |
|---|---|---|---|
| `app/services/skills.py` | `AUTO_CAP` | 70 | highest rating production alone can reach |
| | `BASE_ALPHA`, `QUALITY_ALPHA` | 0.03, 0.2 | how fast ratings / quality averages move |
| | `TRAINING_BUMP`, `MIN_SAMPLES` | 3, 5 | training bonus; updates needed for "enough data" |
| | `LEVELS` | 20/40/60/80 | level bands (the app mirrors them in `awi_rules.dart`) |
| | `STRUGGLING_*`, `READY_RATING`, `REFRESHER_DAYS` | 30, 0.7, 75, 90 | recommendation thresholds |
| `app/services/anomaly.py` | `HIGH_REJECTION_RATE`, `HIGH_REJECTION_MIN_PIECES`, `REPEAT_WINDOW_MIN`, `SPIKE_FACTOR`, `SPIKE_MIN`, `CORRECTION_LIMIT_7D` | 0.30, 10, 10, 5, 20, 3 | flag thresholds |
| `app/services/performance.py` | `MAX_WINDOW_MIN` | 240 | longest elapsed time one update can count |
| | `DOWNTIME_ALERT_MIN`, `QUALITY_REVIEW_*`, `DELAY_REPEAT` | 480, 15 % / 30, 3 | dashboard suggestion thresholds |
| | `ACHIEVEMENTS` | 8 badges | titles, descriptions, bonus XP (applied to the database at start for new badges only) |
| `app/services/corrections.py` | `ERROR_CLASSES` | 9 classes | which classes are external |

## Existing V2.2 configuration
Unchanged: `.env`, ports, backup schedule, clean-up, JWT settings (see guides 04, 17, 19, 32).
