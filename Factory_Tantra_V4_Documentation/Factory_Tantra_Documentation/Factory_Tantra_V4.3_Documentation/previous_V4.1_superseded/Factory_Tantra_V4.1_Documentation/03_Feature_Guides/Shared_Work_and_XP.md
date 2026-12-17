# Shared Work and XP

**The rule behind everything:** work must get finished, and every person who actually worked gets their XP. Nothing is locked to one person.

## For employees
* **My Work** shows the tasks you are on. **Department work you can take part in** shows the open tasks of your department, including tasks a colleague already started ("3 working").
* **Take** (nobody has started it) or **Join** (someone has) puts you on the task. You can also simply log your work: the first time you update a task of your department you are put on it automatically. You never have to ask.
* **Update progress** works for everyone on the task. If a colleague is absent, you continue where they stopped. The task is finished when the pieces are all done; whoever logs the last pieces completes it.
* **Team & history** (desktop) or **TEAM** (phone) shows who is working, how many pieces each person did and rejected, and the full activity history: who, how many, previous and new status, note, time. Nobody's earlier update is ever overwritten.
* **Share** lets you bring another eligible colleague onto the task. They get a notification.
* There is **no leave or remove button**, for anyone, including administrators. Joining is permanent so that history and XP always follow the people who worked. (If an administrator reassigns the "first" person, everyone stays on the task.)
* **Pending XP:** the XP card shows XP carried over (see below) and an estimate of what you will get when your open stages finish. It is an estimate: it changes as colleagues log work and as quality results come in.

## How XP works (order mode)
1. Each order stage (for example Bending for one order) has **one XP pool**. It is calculated by the existing XP rules (complexity, number of parts, quality, on-time delivery).
2. The pool is paid **once**, when the stage is finished (handover), to **everyone who logged work on that stage**, in proportion to the good pieces each person logged. Someone who only joined and never logged work gets nothing. Someone who worked but whose pieces were all rejected still gets a small share (never zero).
3. The pool is **split, never multiplied**: total XP paid = the pool.
4. It does not matter who completes the task, or who was absent on the last day: XP follows the work recorded.
5. Owners and non-floor roles do not earn XP.

### Daily cap: earned XP is never lost
The daily cap (default 120 XP per person per day, set by the owner) limits how much a person is **paid today**. XP above the cap is **carried over** and paid on the following days (oldest first), automatically, when the person opens their XP screen or is next awarded. The owner can switch the setting `cap_mode` to `trim` to restore the old behaviour (excess is dropped).

### Orders cancelled part-way
If an order is cancelled, work already done is still paid: for every stage where people logged work, the stage pool is multiplied by **completed pieces / ordered pieces** and split among the workers as usual (once only). An order cancelled before any work was logged pays nothing. *This rule was chosen by the developer as the recommended default; the owner can ask for a different one.*

## For administrators and the owner
* Departments receive the work, you do not choose individuals for ordinary work. An administrator can still assign a task to a named person (that person becomes the "first" on the task); colleagues can still continue it.
* The activity history of every task is visible to its participants and to managers.
* The audit log records `task.join`, `task.share`, `task.completed` (who completed it), XP awards and cancelled-order settlements.
* Change XP settings (pool, cap, cap mode) under XP settings (owner only).
