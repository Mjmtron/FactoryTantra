# Employee Management and Task Assignment

## Who can do what
| Action | Owner | Admin | Employee |
|---|:-:|:-:|:-:|
| Add employees; edit name, username, phone, department, job title, role; reset passwords | yes | yes (not owner / other admins) | own name, username, phone only |
| Deactivate / reactivate; remove (only never-used accounts) | yes | yes | - |
| Bonus XP | yes | yes | - |
| Default task preferences, maximum active tasks, automatic-assignment switch | yes | yes | read own |
| Availability | any | any | own, except **On leave** |
| Assign, reassign, change priority / deadline, cancel with reason | yes | yes | - |
| Claim an eligible task | yes | yes | yes |

Employment status = account active / inactive (deactivation releases open tasks). Workstation reuses the employee's workstation field.

## DEFAULT TASK PREFERENCES (app: Team -> employee -> TASK PREFERENCES)
Primary preferred task, secondary preferred task, other eligible processes, preferred workstation, automatic assignment on/off,
maximum active tasks (1-50). Example: Rahul, Fabrication - primary Welding, secondary Grinding, other Assembly, max 3.
**V2.2: a default task makes the employee eligible for that stage.** Who may do a stage = employees whose **job title** is linked to it **plus** employees an
administrator gave it as a default task (primary / secondary / other); only when nobody matches, employees of a **department** linked to the stage. Default tasks are
set by administrators only (employees cannot grant themselves work). Among the eligible, preferences also rank people (primary +1.5, secondary +0.75, other +0.25;
ignored for urgent tasks). Whenever default tasks, a job title, a department or leave status change - or the owner turns the automatic switch ON - tasks that were
waiting for a suitable person are assigned immediately.

## Availability
Available, Working, On break, On leave, Unavailable. **Automatic assignment skips only On leave** (and people whose automatic switch is off or who are at their
maximum). An employee does **not** need to be logged in, have the app open or be marked Available: the task simply waits on their list. Penalties in the score:
Working 0.25, On break 1.0, Unavailable 2.0. **Self-claiming** is stricter: On leave and Unavailable cannot claim. Employees set their own availability on the home
screen (tap **Working** again to clear it; it also clears by itself when the last open task is completed); On leave is set by an administrator.

## Self-assignment (app: Available tab)
1. **Available tasks** lists unassigned tasks the employee is eligible for, most urgent first, with priority, deadline, pieces and
   estimated workload. Tasks whose previous stage is unfinished are shown as "not ready" and cannot be claimed.
2. Tap **Claim**, confirm. The server decides atomically: the user row is locked first (so one person cannot exceed their
   maximum with parallel taps), then the task row is locked; a second claimer gets "just taken by another employee" (409).
3. Claiming also checks: availability, eligibility, maximum active tasks, upstream readiness, order is active.

## Automatic assignment (`services/assignment.py`)
Candidates: eligible employees with automatic assignment on, not On leave, below their maximum.
Lowest score wins:
```
score = estimated hours already queued + this task's hours            (std minutes per piece x pending pieces)
      + open task count x 0.5
      + availability penalty (Available 0, Working 0.25, On break 1.0, Unavailable 2.0)
      - preference bonus (primary 1.5, secondary 0.75, other 0.25)    (not for urgent tasks)
tie-break: lower XP, then lower id
```
The weights are constants at the top of the file. Tasks are planned most urgent first. **XP is only a tie-break.** Estimated duration uses
each process's `std_minutes_per_piece` (Settings -> processes; default 1.0 - **set realistic values** or workload ranking is only a count).
Manual reassignment always wins. Admin can run a **dry run** (`POST /tasks/auto-assign {"dry_run": true}`) before applying, and switch
"assign new tasks automatically" on or off (`/settings/auto-assign`).

## Reassign, priority, deadline, cancel
`POST /tasks/{id}/assign`, `PATCH /tasks/{id}/schedule` (priority, deadline - they live on the component), `POST /tasks/{id}/cancel`
(reason required; refused once production exists, nothing is erased). Every change is an audit row; `GET /tasks/{id}/history` lists them,
owner can read all at `GET /audit`.

## Performance (profile page and reports)
Completed tasks, pending tasks, pieces produced, rejected, rejection %, hours on completed tasks, estimated vs actual,
production history. XP is shown but **not used to rate employees**. Reports: `employee-performance-detail`, `department-production`.
