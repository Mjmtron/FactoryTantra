"""Owner/admin intelligence dashboard. Returns MEASURED FACTS and, separately, GENERATED RECOMMENDATIONS (each with
the evidence it rests on). Nothing here changes data."""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import (Achievement, Component, ComponentProcess, Department, Employee, Machine, MachineDowntime, Order,
                        Process, ProcessSkillRequirement, Role, SkillProfile, Suborder, User, UserAchievement,
                        XpTransaction, AssignmentOverride)
from app.services import assignment as asg
from app.services import performance as perf
from app.services import skills as sk
from app.core.permissions import NON_FLOOR_ROLES
from app.models.auth import non_floor_sql


def _now():
    return datetime.now(timezone.utc)


def _open_steps(db: Session):
    q = (select(ComponentProcess).join(Component).join(Suborder).join(Order)
         .where(ComponentProcess.is_enabled.is_(True), ComponentProcess.status.notin_(perf.CLOSED),
                Order.status.in_(["open", "in_progress"])))
    return list(db.scalars(q).unique())


def _deadline(s: ComponentProcess):
    c = s.component
    return c.delivery_date or c.suborder.delivery_date or c.suborder.order.expected_delivery


def build(db: Session, days: int = 30) -> dict:
    since = _now() - timedelta(days=days)
    procs = {p.id: p.name for p in db.scalars(select(Process))}
    people = {u.id: u for u in db.scalars(select(User).join(Role, Role.id == User.role_id)
                                          .where(User.is_active.is_(True), ~non_floor_sql()))}
    emps = {e.user_id: e for e in db.scalars(select(Employee))}
    rows = perf.effective_rows(db, since)

    # ---- workforce
    profiles = list(db.scalars(select(SkillProfile)))
    dist: dict = defaultdict(lambda: defaultdict(int))
    for p in profiles:
        if p.user_id in people:
            dist[procs.get(p.process_id, str(p.process_id))][sk.level_for_rating(p.rating)] += 1
    dep_names = {d.id: d.name for d in db.scalars(select(Department))}
    dep: dict = defaultdict(lambda: [0, 0])
    for r in rows:
        e = emps.get(r["user_id"])
        key = dep_names.get(e.department_id, "No department") if e else "No department"
        dep[key][0] += r["good"]; dep[key][1] += r["rejected"]
    open_steps = _open_steps(db)
    counts, mins = asg.open_task_counts(db), asg.open_task_minutes(db)
    workload = [{"user_id": uid, "name": u.full_name, "open_tasks": counts.get(uid, 0),
                 "queued_hours": round(mins.get(uid, 0.0) / 60, 1)} for uid, u in people.items()]
    recs = sk.recommendations(db)

    # ---- quality
    by_proc: dict = defaultdict(lambda: [0, 0, 0])
    weekly: dict = defaultdict(lambda: [0, 0])
    for r in rows:
        b = by_proc[r["process_id"]]
        b[0] += r["good"]; b[1] += r["rejected"]; b[2] += r["rework"]
        wk = r["at"].date() - timedelta(days=r["at"].weekday())
        weekly[wk.isoformat()][0] += r["good"]; weekly[wk.isoformat()][1] += max(r["rework"], 0)
    tot_g, tot_b = sum(v[0] for v in by_proc.values()), sum(v[1] for v in by_proc.values())

    # ---- productivity / machines
    pstats = perf.productivity_stats(db, since)
    dt: dict = defaultdict(float)
    for d in db.scalars(select(MachineDowntime).where((MachineDowntime.ended_at.is_(None)) | (MachineDowntime.ended_at >= since))):
        s, e = max(d.started_at, since), d.ended_at or _now()
        if e > s:
            dt[d.machine_id] += (e - s).total_seconds() / 60
    machines = {m.id: m.name for m in db.scalars(select(Machine))}
    today = date.today()
    delayed = [s for s in open_steps if _deadline(s) and _deadline(s) < today]
    delayed_by_proc: dict = defaultdict(int)
    for s in delayed:
        delayed_by_proc[procs.get(s.process_id, "")] += 1
    backlog: dict = defaultdict(int)
    for s in open_steps:
        backlog[procs.get(s.process_id, "")] += max(s.pending_qty, 0)

    # ---- xp
    xp_rows = db.execute(select(XpTransaction.bucket, XpTransaction.kind, func.coalesce(func.sum(XpTransaction.amount), 0),
                                func.count()).where(XpTransaction.created_at >= since)
                         .group_by(XpTransaction.bucket, XpTransaction.kind)).all()
    ach_dist = db.execute(select(Achievement.title, func.count(UserAchievement.id)).join(UserAchievement,
                          UserAchievement.achievement_id == Achievement.id, isouter=True)
                          .group_by(Achievement.title).order_by(Achievement.title)).all()
    measured = {
        "window_days": days,
        "workforce": {"active_employees": len(people), "skill_distribution": {k: dict(v) for k, v in dist.items()},
                      "department_quality": {k: {"good": g, "rejected": b, "rate": perf._quality(g, b)} for k, (g, b) in dep.items()},
                      "workload": sorted(workload, key=lambda w: -w["open_tasks"]),
                      "training_needs": sum(1 for r in recs if r["kind"] == "needs_training")},
        "quality": {"good": tot_g, "rejected": tot_b, "rejection_rate": round(tot_b / (tot_g + tot_b), 4) if tot_g + tot_b else None,
                    "by_process": [{"process": procs.get(k, str(k)), "good": g, "rejected": b, "rework": w,
                                    "rate": perf._quality(g, b)} for k, (g, b, w) in sorted(by_proc.items())],
                    "weekly_rework": [{"week": k, "good": g, "rework": w, "rework_rate": round(w / g, 4) if g else None}
                                      for k, (g, w) in sorted(weekly.items())]},
        "productivity": {"by_process": [{"process": procs.get(k, str(k)), "measured_updates": len(v["values"]),
                                         "vs_standard": round(sum(v["values"]) / len(v["values"]), 3)}
                                        for k, v in sorted(pstats.items()) if v["values"]],
                         "machine_downtime_minutes": {machines.get(k, str(k)): round(v, 1) for k, v in dt.items()},
                         "delayed_tasks": len(delayed), "delayed_by_process": dict(delayed_by_proc),
                         "backlog_pieces_by_process": dict(sorted(backlog.items(), key=lambda t: -t[1]))},
        "xp": {"movements": [{"bucket": b, "kind": k, "total": int(t), "entries": n} for b, k, t, n in xp_rows],
               "pending_total": int(db.scalar(select(func.coalesce(func.sum(XpTransaction.amount), 0)).where(
                   XpTransaction.bucket == "pending")) or 0),
               "achievement_distribution": {t: n for t, n in ach_dist}},
        "not_measured": ["attendance", "safety compliance", "material shortages"],
    }

    # ---- recommendations (generated)
    items = []
    for r in recs:
        if r["kind"] in ("needs_training", "ready_for_advanced", "refresher"):
            items.append({"kind": r["kind"], "message": r["message"], "evidence": r["evidence"]})
    for mid, minutes in dt.items():
        if minutes >= perf.DOWNTIME_ALERT_MIN:
            items.append({"kind": "machine_downtime", "message": f"{machines.get(mid, mid)} has abnormal downtime "
                          f"({minutes / 60:.1f} h in {days} days) - consider maintenance.", "evidence": {"minutes": round(minutes, 1)}})
    for name, n in delayed_by_proc.items():
        if n >= perf.DELAY_REPEAT:
            items.append({"kind": "repeated_delays", "message": f"{name} has {n} tasks past their deadline.",
                          "evidence": {"delayed": n}})
    for k, (g, b, w) in by_proc.items():
        if g + b >= perf.QUALITY_REVIEW_MIN and b / (g + b) >= perf.QUALITY_REVIEW_RATE:
            items.append({"kind": "engineering_review", "message": f"{procs.get(k, k)} rejection rate is "
                          f"{b / (g + b):.0%}; a drawing/process review may help (not a staffing issue until checked).",
                          "evidence": {"good": g, "rejected": b}})
    reqs = {r.process_id: r for r in db.scalars(select(ProcessSkillRequirement))}
    for s in open_steps:
        r = reqs.get(s.process_id)
        if r and s.assigned_user_id and r.min_rating > 0 and sk.rating_of(db, s.assigned_user_id, s.process_id) < r.min_rating:
            u = people.get(s.assigned_user_id)
            items.append({"kind": "unqualified_assignment", "message": f"'{s.component.name}' ({procs.get(s.process_id)}) is "
                          f"assigned to {u.full_name if u else s.assigned_user_id}, below the required skill.",
                          "evidence": {"task_id": s.id, "required": r.min_rating, "restricted": r.restricted}})
    return {"measured": measured, "recommendations": {"generated": True,
            "note": "System-generated suggestions based on the evidence shown; they are not facts.", "items": items}}
