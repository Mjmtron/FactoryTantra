# Reports and Analytics

## Owner dashboard (desktop Dashboard, phone Owner dashboard)
Live from the server (`/owner/overview`, `/owner/bottlenecks`, `/owner/delivery`, `/owner/utilisation`, `/owner/capacity`, `/owner/inventory`, needs `dashboard.owner`). It shows only what history supports:
- **Orders on time:** compares the last production entry with the promised delivery date over 180 days; "no data yet" until orders have finished.
- **Bottlenecks:** pending pieces per process; *days to clear* needs about three days of output, otherwise *insufficient history*.
- **Utilisation:** relative indicators from standard minutes of good output against a 480-minute day; not a time clock.
- **Profitability / actual vs estimated cost:** `finance.read` only (owner). Orders without a price are not guessed.

## Reports
`GET /reports` lists kinds; each is fetched with `GET /reports/{kind}` and as `?format=xlsx|pdf` (needs `reports.read`): consumption by department/order/component, inventory movement, material shortages, delayed orders, rejections, employee performance and others. CSV formula injection is neutralised in exports and exports are audited.

## Performance and achievements
`/performance/me` and `/performance/users/{id}`: quality, rework rate, productivity vs standard (1.0 = standard), consistency; attribution to the original employee. Badges (Quality, Productivity, Team Player, Consistency Champion, Skill Growth, Training Mentor) are one-time and pay bonus XP through the ledger.
Desktop tables can be searched, sorted and exported to CSV.
