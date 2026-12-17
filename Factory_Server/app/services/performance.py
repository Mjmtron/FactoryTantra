"""Measured performance: productivity vs standard time (downtime excluded), consistency, per-employee evaluation,
achievements, separate leaderboards and the owner intelligence dashboard.

Everything here READS production history; XP is never an input to an evaluation. Corrections are applied by
attributing each approved correction's difference to the ORIGINAL employee (the reversal log itself is skipped).
Facts ("measured") and suggestions ("recommendations", always labelled generated) are returned separately."""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import (Achievement, Component, ComponentProcess, Department, Employee, Machine, MachineDowntime,
                        Order, Process, ProcessSkillRequirement, ProductionCorrection, ProductionLog, SkillAssessment,
                        SkillProfile, Suborder, TaskContribution, TrainingRecord, User, UserAchievement, XpTransaction)
from app.services import skills as sk
from app.services.audit import audit
from app.services.xp_ledger import post_external
from app.core.permissions import NON_FLOOR_ROLES
from app.models.auth import non_floor_sql

MAX_WINDOW_MIN = 240            # a single update never counts more than 4 working hours of elapsed time
MIN_PRODUCTIVITY_MINUTES = 1.0
CONSISTENCY_MIN_LOGS = 5
DOWNTIME_ALERT_MIN = 480        # >= 8 machine-hours of downtime in the window -> recommendation
QUALITY_REVIEW_RATE, QUALITY_REVIEW_MIN = 0.15, 30
DELAY_REPEAT = 3
BOARD_MIN = {"quality": 30, "productivity": 5, "team": 1, "improvement": 1, "mentoring": 1}
CLOSED = ("completed", "cancelled")

ACHIEVEMENTS = [   # code, title, description, bonus XP  (seeded by bootstrap; criteria evaluated below)
    ("quality_champion", "Quality Champion", "30+ pieces at 98%+ first-pass quality in a month", 60),
    ("productivity_champion", "Productivity Champion", "Met or beat standard time across 5+ updates in a month", 60),
    ("team_player", "Team Player", "Contributed to 3+ shared tasks in a month", 50),
    ("consistency_champion", "Consistency Champion", "10+ active days, 95%+ quality and no corrections in a month", 60),
    ("skill_growth", "Skill Growth", "A verified assessment raised a skill by 10+ points", 50),
    ("training_mentor", "Training Mentor", "Completed 2+ training sessions as the trainer in a month", 50),
    ("problem_solver", "Problem Solver", "Recognised by a manager for solving a production problem", 50),
    ("process_improvement", "Process Improvement", "Recognised by a manager for improving a process", 75),
]
MANUAL_ACHIEVEMENTS = ("problem_solver", "process_improvement")


def _now():
    return datetime.now(timezone.utc)


def _f(x) -> float:
    return float(x or 0)


# ----------------------------------------------------------------------------- productivity / consistency
def downtime_minutes(db: Session, machine_id: int | None, a: datetime, b: datetime) -> float:
    if not machine_id or b <= a:
        return 0.0
    total = 0.0
    for d in db.scalars(select(MachineDowntime).where(MachineDowntime.machine_id == machine_id,
                                                      MachineDowntime.started_at < b)):
        s, e = max(d.started_at, a), min(d.ended_at or b, b)
        if e > s:
            total += (e - s).total_seconds() / 60
    return total


def productivity(db: Session, step: ComponentProcess, user_id: int, pieces: int, at: datetime | None = None,
                 before_log_id: int | None = None) -> float | None:
    """standard minutes / net actual minutes for one update (net = elapsed since the previous update on this task by
    this person, minus machine downtime, capped at MAX_WINDOW_MIN). None when it cannot be measured - which the XP
    engine treats as NEUTRAL, never as a penalty."""
    if pieces <= 0:
        return None
    at = at or _now()
    q = select(ProductionLog.created_at).where(ProductionLog.component_process_id == step.id,
                                               ProductionLog.user_id == user_id, ProductionLog.created_at < at)
    if before_log_id:
        q = q.where(ProductionLog.id < before_log_id)
    base = db.scalar(q.order_by(ProductionLog.id.desc()).limit(1)) or step.started_at
    if base is None or base >= at:
        return None
    elapsed = min((at - base).total_seconds() / 60, MAX_WINDOW_MIN)
    net = elapsed - downtime_minutes(db, step.machine_id, base, at)
    if net < MIN_PRODUCTIVITY_MINUTES:
        return None
    std = pieces * _f(step.process.std_minutes_per_piece)
    return max(0.0, min(std / net, 1.2))


def consistency(db: Session, user_id: int, days: int = 30) -> float | None:
    """0..1 from recent first-pass quality and how rarely entries needed correction. None if too little history."""
    since = _now() - timedelta(days=days)
    rows = [r for r in effective_rows(db, since, user_id=user_id) if r["good"] + r["rejected"] > 0]
    if len(rows) < CONSISTENCY_MIN_LOGS:
        return None
    good = sum(r["good"] for r in rows)
    bad = sum(r["rejected"] for r in rows)
    quality = good / (good + bad) if good + bad else 1.0
    ncorr = db.scalar(select(func.count()).select_from(ProductionCorrection).where(
        ProductionCorrection.original_user_id == user_id, ProductionCorrection.created_at >= since,
        ProductionCorrection.error_class.notin_(("machine_failure", "material_defect", "drawing_error")))) or 0
    return max(0.0, min(1.0, 0.6 * quality + 0.4 * (1 - min(ncorr / len(rows), 1.0))))


# ----------------------------------------------------------------------------- history with corrections applied
# v4.3: the ONE definition of "work that is still live". Operational analytics (bottlenecks, backlog, capacity) use it;
# removed (soft-deleted) orders are never operational, cancelled/completed orders are reported separately.
OPERATIONAL_ORDER_STATUSES = ("open", "in_progress")


def effective_rows(db: Session, since: datetime, until: datetime | None = None, user_id: int | None = None,
                   exclude_removed_orders: bool = False) -> list[dict]:
    """Production rows (log lines + approved corrections). `exclude_removed_orders=True` is for operational analytics
    (capacity/throughput); people's XP and history keep the default so nobody loses credit for work on an archived order."""
    q = (select(ProductionLog, ComponentProcess.process_id).join(ComponentProcess, ComponentProcess.id == ProductionLog.component_process_id)
         .where(ProductionLog.created_at >= since, ProductionLog.note.not_like("CORRECTION #%")))
    if exclude_removed_orders:
        q = q.join(Component, Component.id == ComponentProcess.component_id).join(Suborder, Suborder.id == Component.suborder_id) \
             .join(Order, Order.id == Suborder.order_id).where(Order.status != "removed")
    if until:
        q = q.where(ProductionLog.created_at < until)
    if user_id:
        q = q.where(ProductionLog.user_id == user_id)
    rows = [{"user_id": l.user_id, "process_id": pid, "good": max(l.completed_delta, 0), "rejected": l.rejected_delta,
             "rework": l.rework_delta, "at": l.created_at, "log_id": l.id, "step_id": l.component_process_id}
            for l, pid in db.execute(q)]
    cq = (select(ProductionCorrection, ComponentProcess.process_id)
          .join(ComponentProcess, ComponentProcess.id == ProductionCorrection.component_process_id)
          .where(ProductionCorrection.status == "approved", ProductionCorrection.decided_at >= since))
    if exclude_removed_orders:
        cq = cq.join(Component, Component.id == ComponentProcess.component_id).join(Suborder, Suborder.id == Component.suborder_id) \
              .join(Order, Order.id == Suborder.order_id).where(Order.status != "removed")
    if until:
        cq = cq.where(ProductionCorrection.decided_at < until)
    if user_id:
        cq = cq.where(ProductionCorrection.original_user_id == user_id)
    for c, pid in db.execute(cq):
        rows.append({"user_id": c.original_user_id, "process_id": pid,
                     "good": c.corrected_completed - c.original_completed,
                     "rejected": c.corrected_rejected - c.original_rejected, "rework": 0, "at": c.decided_at,
                     "log_id": None, "step_id": c.component_process_id})
    return rows


def _quality(good: int, rej: int) -> float | None:
    return round(good / (good + rej), 4) if good + rej > 0 else None


def productivity_stats(db: Session, since: datetime, user_id: int | None = None, limit: int = 1500) -> dict:
    """{process_id: {"std": minutes, "net": minutes, "n": updates measured, "values": [...]}}"""
    q = (select(ProductionLog).where(ProductionLog.created_at >= since, ProductionLog.note.not_like("CORRECTION #%"),
                                     (ProductionLog.completed_delta + ProductionLog.rejected_delta) > 0)
         .order_by(ProductionLog.id.desc()).limit(limit))
    if user_id:
        q = q.where(ProductionLog.user_id == user_id)
    out: dict = defaultdict(lambda: {"values": [], "std": 0.0, "net": 0.0})
    for log in db.scalars(q):
        step = db.get(ComponentProcess, log.component_process_id)
        pieces = max(log.completed_delta, 0) + log.rejected_delta
        p = productivity(db, step, log.user_id, pieces, at=log.created_at, before_log_id=log.id)
        if p is None:
            continue
        o = out[step.process_id]
        o["values"].append(p)
        o["std"] += pieces * _f(step.process.std_minutes_per_piece)
    return out


# ----------------------------------------------------------------------------- per-employee evaluation
def user_performance(db: Session, uid: int, days: int = 30) -> dict:
    since = _now() - timedelta(days=days)
    u = db.get(User, uid)
    rows = effective_rows(db, since, user_id=uid)
    good, rej, rework = (sum(r[k] for r in rows) for k in ("good", "rejected", "rework"))
    procs = {p.id: p.name for p in db.scalars(select(Process))}
    team_rows = effective_rows(db, since)
    by_proc: dict = defaultdict(lambda: [0, 0])
    team_by_proc: dict = defaultdict(lambda: [0, 0])
    for r in rows:
        by_proc[r["process_id"]][0] += r["good"]; by_proc[r["process_id"]][1] += r["rejected"]
    for r in team_rows:
        team_by_proc[r["process_id"]][0] += r["good"]; team_by_proc[r["process_id"]][1] += r["rejected"]
    pstats = productivity_stats(db, since, user_id=uid)
    ratings = {s["process_id"]: s for s in sk.user_skills(db, uid)}
    by_process = []
    for pid_, (g, b) in sorted(by_proc.items()):
        pv = pstats.get(pid_, {}).get("values", [])
        by_process.append({"process_id": pid_, "process": procs.get(pid_, ""), "good": g, "rejected": b,
                           "quality": _quality(g, b), "team_quality": _quality(*team_by_proc[pid_]),
                           "productivity": round(sum(pv) / len(pv), 3) if pv else None, "measured_updates": len(pv),
                           "skill_level": ratings.get(pid_, {}).get("level")})
    allp = [v for s in pstats.values() for v in s["values"]]
    corr = list(db.scalars(select(ProductionCorrection).where(ProductionCorrection.original_user_id == uid,
                                                              ProductionCorrection.created_at >= since)))
    by_class: dict = defaultdict(int)
    for c in corr:
        by_class[c.error_class] += 1
    external = sum(1 for c in corr if c.error_class in ("machine_failure", "material_defect", "drawing_error"))
    trainings = list(db.scalars(select(TrainingRecord).where(TrainingRecord.user_id == uid)))
    shared = db.scalar(select(func.count(func.distinct(TaskContribution.component_process_id))).where(
        TaskContribution.user_id == uid, TaskContribution.created_at >= since)) or 0
    from app.services.xp_ledger import balances
    return {
        "user_id": uid, "name": u.full_name if u else "", "window_days": days,
        "quality": {"good": good, "rejected": rej, "first_pass_rate": _quality(max(good - max(rework, 0), 0), rej)
                    if good + rej else None, "rate": _quality(good, rej)},
        "rework_rate": round(rework / good, 4) if good > 0 else None,
        "productivity": {"vs_standard": round(sum(allp) / len(allp), 3) if allp else None, "measured_updates": len(allp),
                         "note": "1.0 = on standard time; machine downtime and long gaps are excluded"},
        "consistency": consistency(db, uid, days),
        "by_process": by_process,
        "skills": sorted(ratings.values(), key=lambda s: -s["rating"]),
        "training": {"completed": sum(1 for t in trainings if t.status == "completed"),
                     "planned": sum(1 for t in trainings if t.status == "planned")},
        "team": {"shared_tasks": shared},
        "corrections": {"count": len(corr), "by_class": dict(by_class), "external_cause": external},
        "xp": balances(db, uid),
        "attendance": {"recorded": False}, "safety_compliance": {"recorded": False},
        "notes": ["XP is shown for transparency and is not a performance rating.",
                  "Compare people only within the same process (see team_quality); shifts and equipment differ.",
                  "Corrections caused by machines, material or drawings are not counted against the employee."]}


# ----------------------------------------------------------------------------- achievements
def _award(db: Session, uid: int, code: str, reason: str) -> bool:
    ach = db.scalar(select(Achievement).where(Achievement.code == code))
    if ach is None or db.scalar(select(UserAchievement).where(UserAchievement.user_id == uid,
                                                              UserAchievement.achievement_id == ach.id)):
        return False
    db.add(UserAchievement(user_id=uid, achievement_id=ach.id))
    if ach.xp_reward:
        post_external(db, uid, "bonus", ach.xp_reward, f"Achievement: {ach.title}. {reason}"[:300], key=f"ach:{uid}:{code}")
    from app.services.notify import notify_users
    notify_users(db, [uid], "achievement", f"Achievement unlocked: {ach.title}", ach.description)
    return True


def evaluate_achievements(db: Session, actor: User, days: int = 30) -> list[dict]:
    """Awards the measured achievements (one-time badges). Idempotent: someone who has a badge never gets it twice."""
    since = _now() - timedelta(days=days)
    rows = effective_rows(db, since)
    per_user: dict = defaultdict(lambda: {"good": 0, "bad": 0, "rework": 0, "days": set()})
    for r in rows:
        p = per_user[r["user_id"]]
        p["good"] += r["good"]; p["bad"] += r["rejected"]; p["rework"] += r["rework"]
        if r["log_id"]:
            p["days"].add(r["at"].date())
    # productivity per user
    up = defaultdict(list)
    q = select(ProductionLog).where(ProductionLog.created_at >= since, ProductionLog.note.not_like("CORRECTION #%"),
                                    (ProductionLog.completed_delta + ProductionLog.rejected_delta) > 0).limit(3000)
    for log in db.scalars(q):
        st = db.get(ComponentProcess, log.component_process_id)
        v = productivity(db, st, log.user_id, max(log.completed_delta, 0) + log.rejected_delta, log.created_at, log.id)
        if v is not None:
            up[log.user_id].append(v)
    corr_users = {c for (c,) in db.execute(select(ProductionCorrection.original_user_id).where(
        ProductionCorrection.created_at >= since))}
    shared = dict(db.execute(select(TaskContribution.user_id, func.count(func.distinct(TaskContribution.component_process_id)))
                             .where(TaskContribution.created_at >= since).group_by(TaskContribution.user_id)).all())
    mentors = dict(db.execute(select(TrainingRecord.trainer_id, func.count()).where(
        TrainingRecord.status == "completed", TrainingRecord.completed_at >= since,
        TrainingRecord.trainer_id.is_not(None)).group_by(TrainingRecord.trainer_id)).all())
    grown = {uid for (uid,) in db.execute(select(SkillAssessment.user_id).where(
        SkillAssessment.created_at >= since, (SkillAssessment.rating_after - SkillAssessment.rating_before) >= 10))}
    given = []

    def give(uid, code, why):
        u = db.get(User, uid)
        if u and u.is_active and not u.is_non_floor and _award(db, uid, code, why):
            given.append({"user_id": uid, "code": code})
    for uid, p in per_user.items():
        q_ = _quality(max(p["good"] - max(p["rework"], 0), 0), p["bad"])
        if p["good"] >= 30 and q_ is not None and q_ >= 0.98:
            give(uid, "quality_champion", f"{p['good']} pieces, first-pass quality {q_:.0%}")
        if len(p["days"]) >= 10 and q_ is not None and q_ >= 0.95 and uid not in corr_users:
            give(uid, "consistency_champion", f"{len(p['days'])} active days")
    for uid, vals in up.items():
        if len(vals) >= 5 and sum(vals) / len(vals) >= 0.95:
            give(uid, "productivity_champion", f"average {sum(vals) / len(vals):.2f} of standard over {len(vals)} updates")
    for uid, n in shared.items():
        if n >= 3:
            give(uid, "team_player", f"{n} shared tasks")
    for uid, n in mentors.items():
        if n >= 2:
            give(uid, "training_mentor", f"{n} sessions delivered")
    for uid in grown:
        give(uid, "skill_growth", "assessment raised a skill by 10+ points")
    audit(db, actor, "achievements.evaluate", "achievements", "", {"days": days, "awarded": given})
    return given


def award_manual(db: Session, actor: User, uid: int, code: str, reason: str) -> bool:
    from fastapi import HTTPException
    if code not in MANUAL_ACHIEVEMENTS:
        raise HTTPException(422, f"Only these are awarded by hand: {', '.join(MANUAL_ACHIEVEMENTS)}")
    if len((reason or "").strip()) < 5:
        raise HTTPException(422, "A reason of at least 5 characters is required")
    u = db.get(User, uid)
    if u is None or not u.is_active or u.is_non_floor:
        raise HTTPException(404, "Employee not found")
    if u.id == actor.id:
        raise HTTPException(403, "You cannot award yourself")
    done = _award(db, uid, code, reason.strip())
    audit(db, actor, "achievements.award", "users", uid, {"code": code, "reason": reason.strip(), "new": done})
    return done


# ----------------------------------------------------------------------------- leaderboards (separate, positive-only)
def leaderboards(db: Session, days: int = 30, top: int = 5) -> dict:
    since = _now() - timedelta(days=days)
    names = {u.id: u.full_name for u in db.scalars(select(User).where(User.is_active.is_(True)))}
    from app.models import Role
    owners = set(db.scalars(select(User.id).join(Role, Role.id == User.role_id).where(non_floor_sql())))
    per: dict = defaultdict(lambda: [0, 0, 0])
    for r in effective_rows(db, since):
        per[r["user_id"]][0] += r["good"]; per[r["user_id"]][1] += r["rejected"]; per[r["user_id"]][2] += r["rework"]
    quality = [(uid, _quality(max(g - max(w, 0), 0), b), g) for uid, (g, b, w) in per.items() if g >= BOARD_MIN["quality"]]
    prod = defaultdict(list)
    q = select(ProductionLog).where(ProductionLog.created_at >= since, ProductionLog.note.not_like("CORRECTION #%"),
                                    (ProductionLog.completed_delta + ProductionLog.rejected_delta) > 0).limit(3000)
    for log in db.scalars(q):
        st = db.get(ComponentProcess, log.component_process_id)
        v = productivity(db, st, log.user_id, max(log.completed_delta, 0) + log.rejected_delta, log.created_at, log.id)
        if v is not None:
            prod[log.user_id].append(v)
    team = db.execute(select(TaskContribution.user_id, func.count(func.distinct(TaskContribution.component_process_id)))
                      .where(TaskContribution.created_at >= since).group_by(TaskContribution.user_id)).all()
    improve = db.execute(select(SkillAssessment.user_id, func.sum(SkillAssessment.rating_after - SkillAssessment.rating_before))
                         .where(SkillAssessment.created_at >= since).group_by(SkillAssessment.user_id)).all()
    mentor = db.execute(select(TrainingRecord.trainer_id, func.count()).where(
        TrainingRecord.status == "completed", TrainingRecord.completed_at >= since,
        TrainingRecord.trainer_id.is_not(None)).group_by(TrainingRecord.trainer_id)).all()

    def board(items, metric):
        items = [(u, v) for u, v in items if u in names and u not in owners and v is not None and v > 0]
        items.sort(key=lambda t: -t[1])
        return [{"user_id": u, "name": names[u], metric: round(float(v), 3)} for u, v in items[:top]]
    return {"window_days": days, "note": "Separate boards; top entries only; minimum activity required.",
            "boards": {
                "quality": board([(u, v) for u, v, _ in quality], "first_pass_quality"),
                "productivity": board([(u, sum(v) / len(v)) for u, v in prod.items() if len(v) >= BOARD_MIN["productivity"]], "vs_standard"),
                "team": board(team, "shared_tasks"),
                "improvement": board(improve, "skill_points_gained"),
                "mentoring": board(mentor, "sessions_delivered")},
            "minimums": BOARD_MIN}
