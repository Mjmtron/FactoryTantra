# Performance, Achievements and the Intelligence Dashboard (V2.3)

## Performance record (`GET /performance/me`, `/performance/users/{id}?days=30`)
Shows: quality (good / rejected, rate, first-pass rate), rework rate, productivity vs standard time (1.0 = on standard; downtime and long gaps excluded; number of updates measured), consistency, quality **by process next to the team's quality on the same process**, skill levels, training counts, correction counts (with how many had an external cause), shared tasks, XP balances (for transparency only). Attendance and safety compliance say `recorded: false` because the system does not track them.
Corrections are attributed to the **original employee** (not to the manager who approved), so numbers reflect what was really produced.
Access: your own record, or `reports.read`. It is separate from XP and is not a ranking.

## Achievements
| Badge | Awarded when (in the last 30 days) |
|---|---|
| Quality Champion | 30+ pieces at 98 %+ first-pass quality |
| Productivity Champion | average 0.95x standard or better over 5+ measured updates |
| Team Player | contributed to 3+ shared tasks |
| Consistency Champion | 10+ active days, 95 %+ quality, no corrections |
| Skill Growth | an assessment raised a skill by 10+ points |
| Training Mentor | completed 2+ sessions as the trainer |
| Problem Solver / Process Improvement | by hand (`POST /achievements/award`, reason required, not for yourself) |
Badges are one-time and pay bonus XP through the ledger. `POST /achievements/evaluate` is safe to run any time (idempotent).

## Leaderboards (`GET /leaderboards`)
Five separate boards: quality, productivity, team, improvement, mentoring. Top 5 only, minimum activity needed (quality needs 30+ pieces, productivity 5+ measured updates). Nobody is shown as last; there is no XP-only board.

## Intelligence dashboard (`GET /dashboard/intelligence?days=30`, needs `dashboard.owner`)
Returns exactly two parts:
* **`measured`** - facts: active employees, skill-level distribution per process, department quality, workload, quality by process and weekly rework, productivity vs standard by process, machine downtime minutes, delayed tasks and backlog, XP movements, pending XP total, achievement counts, and a list of what is **not** measured (attendance, safety compliance, material shortages).
* **`recommendations`** - generated suggestions (`generated: true`), each with `evidence`: employee needs training / ready for advanced work / refresher, abnormal machine downtime (8+ hours in the window), repeated delays (3+ late tasks in a process), engineering review (rejection 15 %+ over 30+ pieces), task assigned to someone below the required skill.
