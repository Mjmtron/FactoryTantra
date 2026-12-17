"""Task assignment: automatic (admin-run or on task creation) and self-service claiming by employees.

ELIGIBILITY (who may do a process):
  1. active employees whose JOB TITLE is linked to the process, PLUS active employees an administrator gave that process
     as a DEFAULT TASK (primary / secondary / other preference). v2.2: default tasks now make a person eligible - before,
     they only ranked people who were already eligible, which looked like "auto-assign ignores default jobs";
  2. only when nobody matches 1: active employees in a DEPARTMENT linked to the process.
Employees additionally need the production.update_own permission. Being logged in to the app, having a phone connected or
being marked Working / On Break / Unavailable does NOT stop automatic assignment (the task simply waits on the employee's
list); only On Leave, the per-employee "automatic assignment" switch and the "maximum active tasks" cap do.

AUTOMATIC ASSIGNMENT scoring (v2.1). For each unassigned task, candidates are the eligible employees who
  * have automatic assignment switched on,
  * are not On Leave / Unavailable,
  * are below their personal "maximum active tasks".
Lowest score wins (all weights are the constants below so they are easy to tune):
  score = estimated hours of work already queued + this task's estimated hours      (WORKLOAD_WEIGHT)
        + open task count * COUNT_WEIGHT
        + availability penalty (Available 0, Working 0.25, On Break 1.0, Unavailable 2.0)
        - preference bonus (primary 1.5, secondary 0.75, other 0.25)
  Urgent tasks (priority 1) ignore the preference bonus: speed matters more than taste.
  Ties are broken by lower XP, then by id (so newer/lower-XP employees still get chances).
Estimated duration = pending pieces x the process's std_minutes_per_piece (configurable per process).
Tasks are planned most-urgent first (priority, then due date).
Manual reassignment always wins; a task keeps its assignee until an administrator changes it.
"""
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import (Component, ComponentProcess, DepartmentProcess, Employee, EmployeeTaskPreference, JobTitle,
                        JobTitleProcess, Order, Process, Suborder, User)
from app.services.settings import auto_assign_enabled

WORKLOAD_WEIGHT = 1.0
COUNT_WEIGHT = 0.5
AVAILABILITY_PENALTY = {"available": 0.0, "working": 0.25, "on_break": 1.0, "unavailable": 2.0}
PREFERENCE_BONUS = {"primary": 1.5, "secondary": 0.75, "other": 0.25}
UNASSIGNABLE_STATES = ("on_leave",)               # automatic assignment skips only people who are On Leave
CLAIM_BLOCKED_STATES = ("on_leave", "unavailable")  # self-claiming needs the employee to be reachable
CLOSED_STATUSES = ("completed", "cancelled")


def _perm_ok(u: User) -> bool:
    from app.core.permissions import NON_FLOOR_ROLES
    return not u.is_non_floor and any(p.code == "production.update_own" for p in u.role.permissions)


def eligible_users(db: Session, process_id: int) -> list[User]:
    by_title = db.scalars(select(User).join(Employee, Employee.user_id == User.id)
                          .join(JobTitle, JobTitle.id == Employee.job_title_id)
                          .join(JobTitleProcess, JobTitleProcess.job_title_id == JobTitle.id)
                          .where(JobTitleProcess.process_id == process_id, User.is_active.is_(True),
                                 JobTitle.is_active.is_(True))).unique().all()
    by_pref = db.scalars(select(User).join(EmployeeTaskPreference, EmployeeTaskPreference.user_id == User.id)
                         .where(EmployeeTaskPreference.process_id == process_id, User.is_active.is_(True))).unique().all()
    seen: set[int] = set()
    users = []
    for u in list(by_title) + list(by_pref):
        if u.id not in seen and _perm_ok(u):
            seen.add(u.id)
            users.append(u)
    if users:
        return users
    by_dept = db.scalars(select(User).join(Employee, Employee.user_id == User.id)
                         .join(DepartmentProcess, DepartmentProcess.department_id == Employee.department_id)
                         .where(DepartmentProcess.process_id == process_id, User.is_active.is_(True))).unique().all()
    return [u for u in by_dept if _perm_ok(u)]


def step_minutes(step: ComponentProcess) -> float:
    return float(step.pending_qty) * float(step.process.std_minutes_per_piece or 1)


def open_tasks_query():
    return select(ComponentProcess).where(ComponentProcess.assigned_user_id.is_not(None),
                                          ComponentProcess.is_enabled.is_(True),
                                          ComponentProcess.status.notin_(CLOSED_STATUSES))


def _unit(step: ComponentProcess):
    """Workload unit of an open step. Whole-order processes (nesting, laser cutting, transport ...) count ONE unit per
    (order, process): a 30-part nesting job must not blow through a 'maximum active tasks' limit of 5. Individual-mode processes
    (bending, buffing, packaging ...) keep counting every part, as before."""
    from app.services.order_ops import update_mode
    if update_mode(step.process) == "whole_order":
        return (step.component.suborder.order_id, step.process_id)
    return (step.id,)


def open_task_counts(db: Session) -> dict[int, int]:
    units: dict[int, set] = {}
    for s in db.scalars(open_tasks_query()).unique():
        units.setdefault(s.assigned_user_id, set()).add(_unit(s))
    return {uid: len(u) for uid, u in units.items()}


def holds_stage(db: Session, user_id: int, order_id: int, process_id: int) -> bool:
    """Does this employee already hold an open step of the same WHOLE-ORDER stage? (then one more part adds no workload unit)"""
    from app.services.order_ops import update_mode
    proc = db.get(Process, process_id)
    if proc is None or update_mode(proc) != "whole_order":
        return False
    return db.scalar(select(ComponentProcess.id).join(Component, Component.id == ComponentProcess.component_id)
                     .join(Suborder, Suborder.id == Component.suborder_id)
                     .where(Suborder.order_id == order_id, ComponentProcess.process_id == process_id,
                            ComponentProcess.assigned_user_id == user_id, ComponentProcess.is_enabled.is_(True),
                            ComponentProcess.status.notin_(CLOSED_STATUSES)).limit(1)) is not None


def open_task_minutes(db: Session) -> dict[int, float]:
    out: dict[int, float] = {}
    for s in db.scalars(open_tasks_query()).unique():
        out[s.assigned_user_id] = out.get(s.assigned_user_id, 0.0) + step_minutes(s)
    return out


def preference_map(db: Session) -> dict[tuple[int, int], str]:
    return {(r.user_id, r.process_id): r.level for r in db.scalars(select(EmployeeTaskPreference))}


def _emp(u: User) -> Employee | None:
    return u.employee


def workload(db: Session, process_id: int | None = None) -> list[dict]:
    """Who could take work, how busy they are, availability and XP - shown to the admin before assigning manually."""
    counts, mins, prefs = open_task_counts(db), open_task_minutes(db), preference_map(db)
    from app.services import skills as sk
    ratings = sk.all_ratings(db)
    reqs = {r.process_id: r for r in db.scalars(select(sk.ProcessSkillRequirement))}
    if process_id:
        users = eligible_users(db, process_id)
    else:
        users = [u for u in db.scalars(select(User).where(User.is_active.is_(True))).unique() if _perm_ok(u)]
    out = []
    for u in users:
        e = _emp(u)
        out.append({"user_id": u.id, "name": u.full_name,
                    "job_title": e.job_title.name if e and e.job_title else None,
                    "open_tasks": counts.get(u.id, 0), "xp": e.xp if e else 0, "level": e.level if e else 1,
                    "availability": e.availability if e else "available",
                    "max_active_tasks": e.max_active_tasks if e else 5,
                    "auto_assign_enabled": e.auto_assign_enabled if e else True,
                    "estimated_hours_queued": round(mins.get(u.id, 0.0) / 60, 2),
                    "preference": prefs.get((u.id, process_id)) if process_id else None})
    return sorted(out, key=lambda r: (r["open_tasks"], r["xp"], r["user_id"]))


def _urgency(s: ComponentProcess):
    c = s.component
    due = c.delivery_date or c.suborder.delivery_date or c.suborder.order.expected_delivery
    return (min(c.priority, c.suborder.priority, c.suborder.order.priority), due is None, due, s.id)


def task_priority(s: ComponentProcess) -> int:
    c = s.component
    return min(c.priority, c.suborder.priority, c.suborder.order.priority)


def plan_assignments(db: Session, steps: list[ComponentProcess]) -> tuple[list[dict], list[dict]]:
    """Pure planning: returns (assignments, unassignable) without changing anything."""
    counts, mins, prefs = open_task_counts(db), open_task_minutes(db), preference_map(db)
    from app.services import skills as sk
    ratings = sk.all_ratings(db)
    reqs = {r.process_id: r for r in db.scalars(select(sk.ProcessSkillRequirement))}
    cache: dict[int, list[User]] = {}
    plan, skipped = [], []
    # v3.1: one order stage = one owner. Parts of the same order and process go to the employee who already holds (or was just
    # given) that stage, so a 30-part nesting job is ONE task for ONE person, not 30 scattered tasks.
    owner: dict[tuple[int, int], int] = {}
    from app.services.order_ops import update_mode
    units = set()
    for st in db.scalars(open_tasks_query()).unique():
        if update_mode(st.process) == "whole_order":
            k = (st.component.suborder.order_id, st.process_id)
            units.add((k[0], k[1], st.assigned_user_id))
            owner.setdefault(k, st.assigned_user_id)
    for s in sorted(steps, key=_urgency):
        if s.assigned_user_id is not None or not s.is_enabled or s.status in CLOSED_STATUSES:
            continue
        everyone = cache.setdefault(s.process_id, eligible_users(db, s.process_id))
        if not everyone:
            skipped.append({"task_id": s.id, "stage": s.process.name, "component": s.component.name,
                            "reason": f"No active employee is linked to '{s.process.name}' (link a job title or department)"})
            continue
        why: list[str] = []
        cands = []
        req = reqs.get(s.process_id)
        for u in everyone:
            e = _emp(u)
            if req and req.restricted and ratings.get((u.id, s.process_id), 0.0) < req.min_rating:
                why.append(f"{u.full_name}: skill {ratings.get((u.id, s.process_id), 0.0):g} is below the "
                           f"{req.min_rating} required for restricted work")
            elif e and not e.auto_assign_enabled:
                why.append(f"{u.full_name}: automatic assignment is off")
            elif e and e.availability in UNASSIGNABLE_STATES:
                why.append(f"{u.full_name}: {e.availability.replace('_', ' ')}")
            elif e and counts.get(u.id, 0) >= e.max_active_tasks and \
                    not (update_mode(s.process) == "whole_order" and (s.component.suborder.order_id, s.process_id, u.id) in units):
                why.append(f"{u.full_name}: at maximum active tasks ({e.max_active_tasks})")
            else:
                cands.append(u)
        if not cands:
            skipped.append({"task_id": s.id, "stage": s.process.name, "component": s.component.name,
                            "reason": "No eligible employee can take it now - " + "; ".join(why)})
            continue
        tmin = step_minutes(s)
        urgent = task_priority(s) <= 1

        def score(u: User) -> tuple:
            e = _emp(u)
            sc = WORKLOAD_WEIGHT * (mins.get(u.id, 0.0) + tmin) / 60 + COUNT_WEIGHT * counts.get(u.id, 0)
            sc += AVAILABILITY_PENALTY.get(e.availability if e else "available", 0.0)
            if not urgent:
                sc -= PREFERENCE_BONUS.get(prefs.get((u.id, s.process_id)), 0.0)
            if req and req.min_rating > 0:      # soft gate: the further below the bar, the less likely to be picked
                sc += max(req.min_rating - ratings.get((u.id, s.process_id), 0.0), 0.0) / 20.0
            return (round(sc, 6), e.xp if e else 0, u.id)

        unit = (s.component.suborder.order_id, s.process_id)
        whole = update_mode(s.process) == "whole_order"
        held = next((u for u in cands if u.id == owner.get(unit)), None) if whole else None
        best = held or min(cands, key=score)
        new_unit = (not whole) or (unit[0], unit[1], best.id) not in units
        plan.append({"task_id": s.id, "stage": s.process.name, "component": s.component.name,
                     "assignee_id": best.id, "assignee": best.full_name,
                     "open_tasks_before": counts.get(best.id, 0), "xp": best.employee.xp if best.employee else 0,
                     "score": score(best)[0], "preference": prefs.get((best.id, s.process_id)),
                     "estimated_minutes": round(tmin, 1)})
        if new_unit:
            counts[best.id] = counts.get(best.id, 0) + 1
        if whole:
            units.add((unit[0], unit[1], best.id))
            owner.setdefault(unit, best.id)
        mins[best.id] = mins.get(best.id, 0.0) + tmin
    return plan, skipped


def auto_assign(db: Session, actor: User, steps: list[ComponentProcess], dry_run: bool = False) -> dict:
    from app.services import production as prod  # local import: production imports workflow, which calls us
    plan, skipped = plan_assignments(db, steps)
    if not dry_run:
        for p in plan:
            prod.assign_unchecked(db, db.get(ComponentProcess, p["task_id"]), p["assignee_id"], None, actor, auto=True)
    return {"dry_run": dry_run, "assigned": plan, "unassignable": skipped}


def assign_pending(db: Session, actor: User | None) -> dict:
    """Assign every still-unassigned task of an active order (used when the automatic switch is turned on, or when job
    titles / default tasks / availability change, so work that was waiting for a suitable person is picked up now)."""
    if actor is None:
        return {"assigned": [], "unassignable": []}
    q = (select(ComponentProcess).join(Component).join(Suborder).join(Order)
         .where(ComponentProcess.assigned_user_id.is_(None), ComponentProcess.is_enabled.is_(True),
                ComponentProcess.status.notin_(CLOSED_STATUSES), Order.status.in_(["open", "in_progress"])))
    return auto_assign(db, actor, list(db.scalars(q).unique()))


def maybe_assign_pending(db: Session, actor: User | None) -> int:
    """If the owner's automatic-assignment switch is ON, pick up waiting tasks now. Returns how many were assigned."""
    if actor is None or not auto_assign_enabled(db):
        return 0
    db.flush()
    return len(assign_pending(db, actor)["assigned"])


def auto_assign_new_steps(db: Session, comp: Component, actor: User | None) -> None:
    """Called when steps are created: if the owner switched automatic assignment on, assign them right away."""
    if actor is None or not auto_assign_enabled(db):
        return
    auto_assign(db, actor, list(comp.steps))


# ------------------------------------------------------------------------------------------ self-service claiming
def can_user_work(db: Session, user: User, process_id: int) -> bool:
    return any(u.id == user.id for u in eligible_users(db, process_id))


def can_user_work_step(db: Session, user: User, step: ComponentProcess) -> bool:
    """V4.2: eligible for the task's process, OR in a department the task was opened to (per-task department access)."""
    if can_user_work(db, user, step.process_id):
        return True
    from app.services import task_departments as td
    return td.user_has_access(db, user, step)


def available_tasks(db: Session, user: User) -> list[tuple[ComponentProcess, dict]]:
    """Unassigned, claimable-looking tasks this employee is eligible for, most urgent first.
    `ready` says whether upstream steps allow work to start now (only ready tasks can be claimed)."""
    from app.services.workflow import dependency_state
    from app.models.production import TaskParticipant
    from app.services import task_sharing as ts
    mine = set(db.scalars(select(TaskParticipant.component_process_id).where(TaskParticipant.user_id == user.id)))
    counts = dict(db.execute(select(TaskParticipant.component_process_id, func.count()).group_by(TaskParticipant.component_process_id)).all())
    # v4.1: department work is SHARED - a task someone already started stays visible to the rest of the department until it is
    # finished. Tasks you already take part in are in "my work" instead.
    q = (select(ComponentProcess).join(Component).join(Suborder).join(Order)
         .where(ComponentProcess.is_enabled.is_(True),
                ComponentProcess.status.notin_(CLOSED_STATUSES), Order.status.in_(["open", "in_progress"])))
    out = []
    elig: dict[int, bool] = {}
    for s in db.scalars(q).unique():
        if s.id in mine or s.assigned_user_id == user.id:
            continue
        if s.process_id not in elig:
            elig[s.process_id] = can_user_work(db, user, s.process_id)
        if s.pending_qty <= 0 or not (elig[s.process_id] or can_user_work_step(db, user, s)):
            continue
        dep = dependency_state(s)
        out.append((s, {"ready": dep["ok"], "waiting_for": dep["reason"], "estimated_minutes": round(step_minutes(s), 1),
                        "shared": s.assigned_user_id is not None, "participants": int(counts.get(s.id, 0))}))
    out.sort(key=lambda t: _urgency(t[0]))
    return out


def claim_task(db: Session, user: User, task_id: int) -> ComponentProcess:
    """Atomic self-assignment. The user row is locked first (so two simultaneous claims by the same person cannot both
    pass the maximum-active check), then the task row is locked; whoever gets the lock second sees it already taken."""
    from app.services import production as prod
    from app.services.audit import audit
    from app.services.events import emit
    from app.services.workflow import dependency_state
    db.scalar(select(User.id).where(User.id == user.id).with_for_update(of=User))
    step = prod.get_step_locked(db, task_id)
    from app.services import task_sharing as ts
    if step.assigned_user_id == user.id or (step.assigned_user_id is not None and ts.is_participant(db, step.id, user.id)):
        return step                                    # v4.1: idempotent - already taking part
    if not step.is_enabled or step.status in CLOSED_STATUSES:
        raise HTTPException(409, "This task is no longer available")
    if step.component.suborder.order.status not in ("open", "in_progress"):
        raise HTTPException(409, "The order of this task is not active")
    e = user.employee
    if e is None or e.availability in CLAIM_BLOCKED_STATES:
        raise HTTPException(409, "Your availability is set to " +
                            (e.availability.replace("_", " ") if e else "unavailable") + " - change it before claiming tasks")
    if not can_user_work_step(db, user, step):
        raise HTTPException(403, f"You are not eligible for '{step.process.name}' (ask an administrator to link your job title or department)")
    active = open_task_counts(db).get(user.id, 0)
    if active >= e.max_active_tasks and not holds_stage(db, user.id, step.component.suborder.order_id, step.process_id):
        raise HTTPException(409, f"You already have {active} active tasks (your maximum is {e.max_active_tasks})")
    dep = dependency_state(step)
    if not dep["ok"]:
        raise HTTPException(409, f"This task cannot start yet: {dep['reason']}")
    from app.services import skills as sk
    sk.check_claim(db, step, user)
    if step.assigned_user_id is not None:               # v4.1: someone already leads it -> you JOIN (work is shared, never locked)
        ts.ensure_participant(db, step, user, "self_join")
        db.flush()
        return step
    ts.ensure_participant(db, step, user, "claim", record_audit=False)   # first one in becomes lead + participant (task.claim is audited below)
    audit(db, user, "task.claim", "component_process", step.id,
          {"assignee": user.id, "process": step.process.name, "component_id": step.component_id})
    emit(db, "task.changed", {"step_id": step.id, "status": step.status}, permission="orders.read")
    db.flush()
    return step
