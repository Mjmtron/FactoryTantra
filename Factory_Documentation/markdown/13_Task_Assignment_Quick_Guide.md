# Task Assignment - Quick Guide

Detailed rules are in `08_Employee_Management_and_Task_Assignment`. This is the daily routine.

## Administrator
1. **Set the ground rules once**: link each job title to the stages it can do (Settings -> Job titles), give each employee a department and job title,
   set realistic `std_minutes_per_piece` per process, and each employee's maximum active tasks.
2. **Let the system propose**: Tasks tab -> *Auto-assign* -> **dry run** shows who would get what and why a task cannot be assigned (nobody linked,
   everyone on leave, at their maximum...). Apply when happy. Optionally switch on "assign new tasks automatically".
3. **Override by hand** any time: assign / reassign a task, change its priority or deadline, or cancel it with a reason (not possible once production is recorded).
   Employees get a notification; every change is in the audit history.
4. **Watch the load**: the workload list shows open tasks, queued hours, availability and XP per eligible employee; the **bottlenecks** report compares pending
   work with the capacity of the people who can do it.

## Employee
1. Set your availability on the home screen (Available, Working, On break, Unavailable).
2. **My tasks** (Home / Update) are the ones assigned to you. Open **Available** to see other tasks you are allowed to do; **Claim** one and confirm.
3. If someone else got it first you are told immediately; nothing is double-booked. Tasks marked "not ready" wait for the previous stage.
4. Record progress on your task; mandatory fields are marked `*`; your entries are kept if something is missing or the server is unreachable.

## Why a task is not offered to / assigned to someone
Not eligible (no linked job title, no default task for the stage, and department not linked), On leave (automatic) / On leave or Unavailable (self-claim), at their maximum active tasks, automatic assignment switched off for them,
previous stage not finished, order not open.
