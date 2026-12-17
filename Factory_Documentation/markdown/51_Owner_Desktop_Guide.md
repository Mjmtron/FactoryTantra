# Owner Console (desktop browser)

Open `http://<server-ip>:8000/owner-console/` on the factory network, or the HTTPS address you set up (guide 52).
Sign in with your normal owner (or admin) account. Staff without the owner-dashboard permission are refused.
The session is kept in an **HttpOnly cookie** that scripts cannot read; it ends after 12 hours (configurable) or when you sign out.

## Pages
| Page | Shows | Data it uses |
|---|---|---|
| Business overview | orders by status, pieces done, rejection rate, on-time delivery, orders at risk, current bottleneck, revenue / expenses by month | production history, orders, entered finance |
| Orders at risk | order, customer, delivery, remaining pieces, department, expected completion, risk, reason | recent output rate per department x waiting backlog |
| Departments & bottlenecks | days of work waiting per department, downtime, staff, delayed steps | output history, machine downtime |
| Capacity planning | per-department daily / weekly capacity, committed work, room for new work | output history (**an estimate**) |
| Quality & rejections | rejection rate per department, by machine, material and drawing, repeated-reject drawings | production logs (not per person) |
| Employee & machine utilisation | standard minutes produced vs an 8-hour day | production logs, process standards |
| Inventory intelligence | below-minimum, days of cover, no movement in 90 days | inventory transactions |
| Profitability (owner only) | price, actual vs estimated cost, contribution, margin, what is missing | **only what was entered** |
| Storage health | space breakdown, growth, disk, duplicates, backups, clean-up preview/run | Storage Guardian |
| Security | failed sign-ins, suspicious addresses | audit log |

Every table can be sorted, filtered and **exported to CSV** (formula-injection safe). Pick the period at the top (7-180 days).

## How to read the numbers (important)
* A department needs **at least 3 days with recorded output** before the console predicts anything for it; otherwise it says
  "insufficient history" instead of inventing a figure.
* Risk levels: *late* (delivery date passed, work remains), *high* (estimated queue time longer than the days left), *medium*
  (within 20 % of it), *low*, *insufficient data*, *no delivery date*. The estimate is conservative: every remaining department
  must clear its whole backlog at its recent daily pace. Treat it as an **early warning**.
* Capacity and utilisation assume an 8-hour working day (480 minutes) and ignore breakdowns, holidays and material shortages.
* Rejections are shown by department, machine, material and drawing, **not by person**: with today's data, machine faults, bad
  material and drawing errors cannot be told apart from operator error. Defect categories are not recorded yet.
* Finance: nothing is estimated for you. Enter the customer price and cost entries on the order (`#finance/<order id>` in the
  console). Each cost is *actual* or *estimate*; contribution is calculated from price minus **actual** costs only; the figure with
  estimates is shown separately. A wrong entry is voided with a reason and stays in the history.

## Not in the console yet
Order-by-order drill-down charts, side-by-side period comparisons, PDF report export (CSV only), employee availability in the
bottleneck model, delivery / dispatch tracking.
