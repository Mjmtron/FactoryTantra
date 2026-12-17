"""Owner-mode business intelligence (v3.0). Read-only. Every block says what it is based on; where source data is
missing the value is None and the reason is listed under `missing` - nothing is invented.

Assumptions (stated in every response that uses them): a working day is 480 minutes; rates come from days on which a
process actually produced output; delivery completion time = last production entry of the order."""
import math
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import (Component, ComponentProcess, InventoryItem, InventoryTransaction, Machine, MachineDowntime, Material, Order,
                        OrderCost, OrderFinancial, Process, ProductionLog, Suborder, User)
from app.services import performance as perf

WORKDAY_MIN = 480
MIN_HISTORY_DAYS = 3
ASSUMPTIONS = {"working_day_minutes": WORKDAY_MIN, "min_days_of_output_for_rate": MIN_HISTORY_DAYS}


def _now():
    return datetime.now(timezone.utc)


def _since(days: int) -> datetime:
    return _now() - timedelta(days=max(days, 1))


def _open_steps(db: Session) -> list[ComponentProcess]:
    q = (select(ComponentProcess).join(Component).join(Suborder).join(Order)
         .where(ComponentProcess.is_enabled.is_(True), ComponentProcess.status.notin_(perf.CLOSED),
                Order.status.in_(perf.OPERATIONAL_ORDER_STATUSES)))
    return list(db.scalars(q).unique())


def _deadline(s: ComponentProcess):
    c = s.component
    return c.delivery_date or c.suborder.delivery_date or c.suborder.order.expected_delivery


def process_rates(db: Session, days: int = 30) -> dict:
    """{process_id: {name, pieces, output_days, per_day, per_week, sufficient}} from real output days."""
    procs = {p.id: p for p in db.scalars(select(Process))}
    rows = perf.effective_rows(db, _since(days), exclude_removed_orders=True)
    pieces, dates = defaultdict(int), defaultdict(set)
    for r in rows:
        if r["good"] > 0:
            pieces[r["process_id"]] += r["good"]
            dates[r["process_id"]].add(r["at"].date())
    out = {}
    weeks = max(days / 7, 1)
    for pid, p in procs.items():
        nd = len(dates[pid])
        per_day = pieces[pid] / nd if nd else None
        out[pid] = {"process": p.name, "pieces": pieces[pid], "output_days": nd, "per_day": round(per_day, 2) if per_day else None,
                    "working_days_per_week": round(nd / weeks, 2) if nd else None,
                    "per_week": round(per_day * nd / weeks, 1) if per_day else None, "sufficient": nd >= MIN_HISTORY_DAYS}
    return out


def _backlog(db: Session):
    pend, steps = defaultdict(int), defaultdict(int)
    for s in _open_steps(db):
        pend[s.process_id] += max(s.pending_qty, 0)
        steps[s.process_id] += 1
    return pend, steps


def bottlenecks(db: Session, days: int = 30) -> dict:
    rates = process_rates(db, days)
    pend, nsteps = _backlog(db)
    since = _since(days)
    dt_by_machine = defaultdict(float)
    for d in db.scalars(select(MachineDowntime).where((MachineDowntime.ended_at.is_(None)) | (MachineDowntime.ended_at >= since))):
        s, e = max(d.started_at, since), d.ended_at or _now()
        if e > s:
            dt_by_machine[d.machine_id] += (e - s).total_seconds() / 60
    machines = {m.id: m for m in db.scalars(select(Machine))}
    proc_machine_dt = defaultdict(float)
    for mid, mins in dt_by_machine.items():       # machine -> processes it ran in the window
        for (pid,) in db.execute(select(ComponentProcess.process_id).join(ProductionLog, ProductionLog.component_process_id == ComponentProcess.id)
                                 .where(ProductionLog.machine_id == mid, ProductionLog.created_at >= since).distinct()):
            proc_machine_dt[pid] += mins
    from app.models import Employee, JobTitleProcess
    staff = defaultdict(int)
    for pid, n in db.execute(select(JobTitleProcess.process_id, func.count(Employee.id))
                             .join(Employee, Employee.job_title_id == JobTitleProcess.job_title_id)
                             .group_by(JobTitleProcess.process_id)).all():
        staff[pid] = n
    delayed = defaultdict(int)
    for s in _open_steps(db):
        dl = _deadline(s)
        if dl and dl < date.today():
            delayed[s.process_id] += 1
    rows = []
    for pid, r in rates.items():
        if not pend[pid] and not r["pieces"]:
            continue
        days_to_clear = round(pend[pid] / r["per_day"], 1) if r["per_day"] else None
        rows.append({"process": r["process"], "pending_pieces": pend[pid], "open_steps": nsteps[pid], "pieces_per_day": r["per_day"],
                     "days_to_clear_backlog": days_to_clear if r["sufficient"] else None, "history_days": r["output_days"],
                     "machine_downtime_minutes": round(proc_machine_dt[pid], 1), "employees_with_matching_job_title": staff[pid],
                     "delayed_steps": delayed[pid],
                     "confidence": "ok" if r["sufficient"] else "insufficient history (needs %d days of output)" % MIN_HISTORY_DAYS})
    ranked = sorted((x for x in rows if x["days_to_clear_backlog"] is not None), key=lambda x: -x["days_to_clear_backlog"])
    return {"window_days": days, "assumptions": ASSUMPTIONS, "processes": sorted(rows, key=lambda x: -(x["days_to_clear_backlog"] or -1)),
            "bottleneck": ranked[0] if ranked and ranked[0]["days_to_clear_backlog"] > 0 else None,
            "missing": [x["process"] for x in rows if x["days_to_clear_backlog"] is None and x["pending_pieces"] > 0],
            "method": "days_to_clear = pending pieces / average pieces per day on days the process produced output"}


RISK_ORDER = {"late": 0, "high": 1, "medium": 2, "low": 3, "insufficient_data": 4, "no_delivery_date": 5}


def delay_risk(db: Session, days: int = 30) -> dict:
    rates = process_rates(db, days)
    pend, _ = _backlog(db)
    backlog_days = {pid: (pend[pid] / r["per_day"] if r["per_day"] and r["sufficient"] else None) for pid, r in rates.items()}
    today = date.today()
    by_comp = defaultdict(list)
    for s in _open_steps(db):
        by_comp[s.component_id].append(s)
    orders: dict = {}
    for cid, steps in by_comp.items():
        c = steps[0].component
        o = c.suborder.order
        steps.sort(key=lambda s: s.sequence)
        waits = [(backlog_days.get(s.process_id), s) for s in steps]
        known = all(w is not None for w, _ in waits)
        eta_days = sum(w for w, _ in waits) if known else None
        longest = max((x for x in waits if x[0] is not None), key=lambda x: x[0], default=(None, None))[1]
        dl = _deadline(steps[0])
        remaining = sum(max(s.pending_qty, 0) for s in steps[-1:])        # pieces still to leave the last stage
        if dl is None:
            risk = "no_delivery_date"
        elif dl < today:
            risk = "late"
        elif eta_days is None:
            risk = "insufficient_data"
        else:
            slack = (dl - today).days
            risk = "high" if eta_days > slack else "medium" if eta_days > 0.8 * slack else "low"
        rec = orders.setdefault(o.id, {"order_id": o.id, "order_number": o.order_number, "company": o.company.name if o.company else "",
                                       "delivery_date": o.expected_delivery, "remaining_pieces": 0, "current_departments": set(),
                                       "worst": None, "eta_days": None, "reason": ""})
        rec["remaining_pieces"] += remaining
        rec["current_departments"].add(steps[0].process.name)
        cand = (RISK_ORDER[risk], risk, eta_days, longest, dl)
        if rec["worst"] is None or cand[0] < rec["worst"][0] or (cand[0] == rec["worst"][0] and (eta_days or 0) > (rec["worst"][2] or 0)):
            rec["worst"] = cand
    out = []
    for rec in orders.values():
        _, risk, eta, longest, dl = rec.pop("worst")
        eta_date = (today + timedelta(days=math.ceil(eta))) if eta is not None else None
        reason = {"late": "Delivery date has passed and work remains",
                  "high": f"Estimated {eta:.1f} working-days of queue ahead vs {(dl - today).days} days to delivery" if eta is not None and dl else "",
                  "medium": "Little slack between the estimated queue time and the delivery date",
                  "low": "Estimated queue time fits comfortably before delivery",
                  "insufficient_data": "Not enough production history for one of the remaining departments",
                  "no_delivery_date": "No delivery date set"}[risk]
        if longest is not None and risk in ("high", "medium", "late"):
            reason += f"; slowest stage: {longest.process.name}"
        rec.update(current_departments=sorted(rec["current_departments"]), delay_risk=risk, expected_completion=eta_date, estimated_queue_days=round(eta, 1) if eta is not None else None,
                   reason=reason)
        out.append(rec)
    out.sort(key=lambda r: (RISK_ORDER[r["delay_risk"]], str(r["delivery_date"] or "9999")))
    return {"assumptions": ASSUMPTIONS, "orders": out,
            "method": "Conservative estimate: each remaining stage must clear that department's whole backlog at its recent daily rate. Treat as an early warning, not a promise."}


def capacity(db: Session, horizon_days: int = 14, days: int = 30) -> dict:
    rates = process_rates(db, days)
    pend, _ = _backlog(db)
    used = {pid for pid, n in pend.items() if n}
    rows, missing = [], []
    for pid, r in rates.items():
        if pid not in used and not r["pieces"]:
            continue
        if not (r["sufficient"] and r["per_day"]):
            if pid in used:
                missing.append(r["process"])
            rows.append({"process": r["process"], "daily_capacity": None, "weekly_capacity": None, "committed_pieces": pend[pid],
                         "available_in_horizon": None, "note": "insufficient production history"})
            continue
        wd = r["working_days_per_week"] / 7 * horizon_days            # expected working days inside the horizon
        cap = r["per_day"] * wd
        rows.append({"process": r["process"], "daily_capacity": r["per_day"], "weekly_capacity": r["per_week"], "committed_pieces": pend[pid],
                     "capacity_in_horizon": round(cap), "available_in_horizon": round(cap - pend[pid]), "note": ""})
    avail = [r["available_in_horizon"] for r in rows if r["available_in_horizon"] is not None]
    avg_order = db.scalar(select(func.avg(Component.required_qty)))
    extra_pieces = min(avail) if avail else None
    return {"horizon_days": horizon_days, "history_days": days, "assumptions": ASSUMPTIONS, "departments": rows, "missing_history": missing,
            "additional_capacity_pieces": max(extra_pieces, 0) if extra_pieces is not None else None,
            "limiting_department": next((r["process"] for r in rows if r["available_in_horizon"] == extra_pieces), None) if avail else None,
            "average_pieces_per_component": round(float(avg_order), 1) if avg_order else None,
            "estimate": True,
            "note": "Estimate from actual output days; machine breakdowns, holidays and material shortages are not modelled."
                    + (" Some departments lack history, so the figure may be optimistic." if missing else "")}


def quality(db: Session, days: int = 30) -> dict:
    since = _since(days)
    procs = {p.id: p.name for p in db.scalars(select(Process))}
    rows = perf.effective_rows(db, since)
    by_p = defaultdict(lambda: [0, 0, 0])
    weekly = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for r in rows:
        b = by_p[r["process_id"]]
        b[0] += r["good"]; b[1] += r["rejected"]; b[2] += r["rework"]
        wk = (r["at"].date() - timedelta(days=r["at"].weekday())).isoformat()
        weekly[procs.get(r["process_id"], "?")][wk][0] += r["good"]; weekly[procs.get(r["process_id"], "?")][wk][1] += r["rejected"]
    base = (select(ProductionLog, ComponentProcess, Component).join(ComponentProcess, ComponentProcess.id == ProductionLog.component_process_id)
            .join(Component, Component.id == ComponentProcess.component_id)
            .where(ProductionLog.created_at >= since, ProductionLog.rejected_delta > 0, ProductionLog.note.not_like("CORRECTION #%")))
    by_machine, by_material, by_drawing = defaultdict(int), defaultdict(int), defaultdict(lambda: [0, set()])
    machines = {m.id: m.name for m in db.scalars(select(Machine))}
    mats = {m.id: m.name for m in db.scalars(select(Material))}
    for l, s, c in db.execute(base):
        by_machine[machines.get(l.machine_id, "No machine recorded")] += l.rejected_delta
        by_material[f"{mats.get(c.material_id, '?')} {c.thickness_mm or ''} mm".strip()] += l.rejected_delta
        d = by_drawing[c.drawing_number or c.name]
        d[0] += l.rejected_delta; d[1].add(l.created_at.date())
    return {"window_days": days,
            "by_department": [{"process": procs.get(k, str(k)), "good": g, "rejected": b, "rework": w,
                               "rejection_rate": round(b / (g + b), 4) if g + b else None} for k, (g, b, w) in sorted(by_p.items())],
            "weekly_trend": {p: [{"week": w, "good": v[0], "rejected": v[1], "rate": round(v[1] / (v[0] + v[1]), 4) if v[0] + v[1] else None}
                                 for w, v in sorted(ws.items())] for p, ws in weekly.items()},
            "rejections_by_machine": dict(sorted(by_machine.items(), key=lambda t: -t[1])),
            "rejections_by_material_thickness": dict(sorted(by_material.items(), key=lambda t: -t[1])),
            "recurring_by_drawing": sorted(({"drawing": k, "rejected": v[0], "days_with_rejects": len(v[1])} for k, v in by_drawing.items() if len(v[1]) >= 2),
                                           key=lambda x: -x["rejected"])[:10],
            "defect_categories": {"available": False, "note": "Defect categories are not recorded yet (planned: inspection records). Rejections are counted, not classified."},
            "fairness_note": "Rejections are shown by department, machine, material and drawing - not by person - because machine faults, material defects and drawing errors cannot be told apart from operator error with the data recorded today."}


def utilisation(db: Session, days: int = 30) -> dict:
    since = _since(days)
    std = {p.id: float(p.std_minutes_per_piece or 1) for p in db.scalars(select(Process))}
    emps, macs = defaultdict(lambda: [0.0, set(), 0]), defaultdict(lambda: [0.0, set(), 0])
    all_days = set()
    for l, pid in db.execute(select(ProductionLog, ComponentProcess.process_id).join(ComponentProcess, ComponentProcess.id == ProductionLog.component_process_id)
                             .where(ProductionLog.created_at >= since, ProductionLog.completed_delta > 0, ProductionLog.note.not_like("CORRECTION #%"))):
        m = l.completed_delta * std.get(pid, 1.0)
        d = l.created_at.date()
        all_days.add(d)
        e = emps[l.user_id]; e[0] += m; e[1].add(d); e[2] += l.completed_delta
        if l.machine_id:
            k = macs[l.machine_id]; k[0] += m; k[1].add(d); k[2] += l.completed_delta
    names = {u.id: u.full_name for u in db.scalars(select(User))}
    mnames = {m.id: m.name for m in db.scalars(select(Machine))}
    dt = defaultdict(float)
    for d in db.scalars(select(MachineDowntime).where((MachineDowntime.ended_at.is_(None)) | (MachineDowntime.ended_at >= since))):
        s, e = max(d.started_at, since), d.ended_at or _now()
        if e > s:
            dt[d.machine_id] += (e - s).total_seconds() / 60
    n_days = max(len(all_days), 1)
    return {"window_days": days, "factory_working_days_observed": len(all_days), "assumptions": ASSUMPTIONS,
            "employees": sorted([{"user_id": u, "name": names.get(u, "?"), "active_days": len(v[1]), "pieces": v[2],
                                  "standard_minutes_produced": round(v[0]), "utilisation_vs_workday": round(v[0] / (len(v[1]) * WORKDAY_MIN), 3)}
                                 for u, v in emps.items()], key=lambda x: -x["standard_minutes_produced"]),
            "machines": sorted([{"machine_id": m, "name": mnames.get(m, "?"), "active_days": len(v[1]), "pieces": v[2],
                                 "standard_minutes_produced": round(v[0]), "utilisation_vs_factory_days": round(v[0] / (n_days * WORKDAY_MIN), 3),
                                 "downtime_minutes": round(dt.get(m, 0.0), 1)} for m, v in macs.items()], key=lambda x: -x["standard_minutes_produced"]),
            "method": "standard minutes (process standard x good pieces) divided by an assumed 480-minute day. A relative indicator, not a time clock; waiting and setup time are not recorded."}


def inventory_intel(db: Session, days: int = 30) -> dict:
    since = _since(days)
    cons = {i: -float(q) for i, q in db.execute(select(InventoryTransaction.item_id, func.sum(InventoryTransaction.qty_delta))
                                                .where(InventoryTransaction.created_at >= since, InventoryTransaction.qty_delta < 0,
                                                       InventoryTransaction.kind.in_(["consume", "remove", "scrap", "damage"]))
                                                .group_by(InventoryTransaction.item_id)).all()}
    last_move = {i: t for i, t in db.execute(select(InventoryTransaction.item_id, func.max(InventoryTransaction.created_at))
                                             .group_by(InventoryTransaction.item_id)).all()}
    low, cover, dead = [], [], []
    for it in db.scalars(select(InventoryItem).where(InventoryItem.is_archived.is_(False))):
        avail = float(it.quantity - it.reserved_quantity)
        if it.min_stock and float(it.quantity) <= float(it.min_stock):
            low.append({"item_id": it.id, "name": it.name, "quantity": float(it.quantity), "min_stock": float(it.min_stock), "unit": it.unit})
        used = cons.get(it.id, 0.0)
        if used > 0:
            cover.append({"item_id": it.id, "name": it.name, "available": avail, "used_in_window": used,
                          "days_of_cover": round(avail / (used / days), 1)})
        lm = last_move.get(it.id)
        if it.quantity > 0 and (lm is None or lm < _now() - timedelta(days=90)):
            dead.append({"item_id": it.id, "name": it.name, "quantity": float(it.quantity), "last_movement": lm})
    return {"window_days": days, "below_minimum": low, "days_of_cover": sorted(cover, key=lambda x: x["days_of_cover"])[:20],
            "no_movement_90_days": dead[:20], "note": "Stock values are not shown: unit prices are not stored on inventory items."}


# ------------------------------------------------------------------ finance
def _money(x) -> float:
    return float(Decimal(x or 0))


def order_profit(db: Session, order: Order) -> dict:
    fin = db.get(OrderFinancial, order.id)
    costs = list(db.scalars(select(OrderCost).where(OrderCost.order_id == order.id, OrderCost.voided_at.is_(None))))
    actual, est = defaultdict(Decimal), defaultdict(Decimal)
    for c in costs:
        (actual if c.basis == "actual" else est)[c.kind] += c.amount
    price = fin.customer_price if fin else None
    a_tot, e_tot = sum(actual.values(), Decimal(0)), sum(est.values(), Decimal(0))
    missing = []
    if price is None:
        missing.append("customer price not entered")
    if not costs:
        missing.append("no cost entries")
    elif not actual:
        missing.append("only estimated costs entered")
    res = {"order_id": order.id, "order_number": order.order_number, "status": order.status, "customer_price": _money(price) if price is not None else None,
           "actual_cost": _money(a_tot) if actual else None, "estimated_cost": _money(e_tot) if est else None,
           "actual_by_kind": {k: _money(v) for k, v in actual.items()}, "estimated_by_kind": {k: _money(v) for k, v in est.items()},
           "contribution_actual": None, "margin_pct_actual": None, "contribution_if_estimates_used": None, "missing": missing}
    if price is not None and actual:
        res["contribution_actual"] = _money(price - a_tot)
        res["margin_pct_actual"] = round(float((price - a_tot) / price * 100), 1) if price else None
    if price is not None and (actual or est):
        res["contribution_if_estimates_used"] = _money(price - a_tot - e_tot)
    # v4.1 cost variance = actual - estimate, ONLY where both exist (a missing side is never treated as zero). Positive = over estimate.
    both = [k for k in actual if k in est]
    res["variance_by_kind"] = {k: _money(actual[k] - est[k]) for k in both}
    res["variance_total"] = _money(sum((actual[k] - est[k] for k in both), Decimal(0))) if both else None   # matched types only: a missing estimate is NOT zero
    res["variance_note"] = ("Compared only for cost types that have BOTH an estimate and an actual entry." if both else
                            "No cost type has both an estimate and an actual entry yet, so no variance can be shown.")
    res["complete"] = not missing
    return res


def profitability(db: Session, days: int = 365) -> dict:
    orders = list(db.scalars(select(Order).where(Order.status != "removed").order_by(Order.id.desc()).limit(500)).unique())
    rows = [order_profit(db, o) for o in orders]
    comp = [r for r in rows if r["contribution_actual"] is not None]
    return {"orders": rows, "orders_with_complete_data": len(comp), "orders_total": len(rows),
            "total_price_where_known": round(sum(r["customer_price"] or 0 for r in rows), 2),
            "total_actual_cost_where_known": round(sum(r["actual_cost"] or 0 for r in rows), 2),
            "total_contribution_actual": round(sum(r["contribution_actual"] for r in comp), 2) if comp else None,
            "note": "Actual and estimated costs are kept apart. Contribution is only computed where both a price and actual costs exist."}


def revenue_expenses(db: Session) -> dict:
    """Monthly view built ONLY from entered prices (by order completion month) and cost entries (by incurred date)."""
    rev = defaultdict(float)
    for o, f in db.execute(select(Order, OrderFinancial).join(OrderFinancial, OrderFinancial.order_id == Order.id)
                           .where(Order.status == "completed", OrderFinancial.customer_price.is_not(None))):
        last = db.scalar(select(func.max(ProductionLog.created_at)).join(ComponentProcess, ComponentProcess.id == ProductionLog.component_process_id)
                         .join(Component, Component.id == ComponentProcess.component_id).join(Suborder, Suborder.id == Component.suborder_id)
                         .where(Suborder.order_id == o.id)) or o.updated_at
        rev[last.strftime("%Y-%m")] += float(f.customer_price)
    exp, by_kind = defaultdict(float), defaultdict(float)
    for c in db.scalars(select(OrderCost).where(OrderCost.voided_at.is_(None), OrderCost.basis == "actual")):
        exp[c.incurred_on.strftime("%Y-%m")] += float(c.amount)
        by_kind[c.kind] += float(c.amount)
    months = sorted(set(rev) | set(exp))
    return {"months": [{"month": m, "revenue_completed_orders": round(rev.get(m, 0), 2), "actual_expenses": round(exp.get(m, 0), 2)} for m in months],
            "actual_expenses_by_kind": {k: round(v, 2) for k, v in by_kind.items()},
            "note": "Revenue = entered customer price of orders completed in that month. Expenses = actual cost entries only. Estimates are excluded."}


def delivery_performance(db: Session, days: int = 180) -> dict:
    since = _since(days)
    rows = []
    for o in db.scalars(select(Order).where(Order.status == "completed", Order.expected_delivery.is_not(None))).unique():
        last = db.scalar(select(func.max(ProductionLog.created_at)).join(ComponentProcess, ComponentProcess.id == ProductionLog.component_process_id)
                         .join(Component, Component.id == ComponentProcess.component_id).join(Suborder, Suborder.id == Component.suborder_id)
                         .where(Suborder.order_id == o.id))
        if not last or last < since:
            continue
        late = (last.date() - o.expected_delivery).days
        rows.append({"order_number": o.order_number, "expected": o.expected_delivery, "last_production": last.date(), "days_late": max(late, 0)})
    on_time = sum(1 for r in rows if r["days_late"] == 0)
    return {"window_days": days, "orders_measured": len(rows), "on_time": on_time,
            "on_time_rate": round(on_time / len(rows), 3) if rows else None, "late_orders": [r for r in rows if r["days_late"] > 0][:20],
            "note": "Completion time = last production entry of the order (dispatch/transport is not tracked yet)."}


def overview(db: Session, days: int = 30) -> dict:
    since = _since(days)
    rows = perf.effective_rows(db, since)
    good, rej = sum(r["good"] for r in rows), sum(r["rejected"] for r in rows)
    st = dict(db.execute(select(Order.status, func.count()).where(Order.status != "removed").group_by(Order.status)).all())
    delay = delay_risk(db, days)
    risk_counts = defaultdict(int)
    for o in delay["orders"]:
        risk_counts[o["delay_risk"]] += 1
    bn = bottlenecks(db, days)
    return {"window_days": days, "orders_by_status": st, "pieces_completed_in_window": good, "pieces_rejected_in_window": rej,
            "rejection_rate": round(rej / (good + rej), 4) if good + rej else None, "orders_at_risk": {k: v for k, v in risk_counts.items()},
            "bottleneck": bn["bottleneck"], "delivery": delivery_performance(db), "finance": revenue_expenses(db)}
