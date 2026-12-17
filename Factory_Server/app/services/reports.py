"""Report builders. Each returns {"title", "columns", "rows"}; exporters turn that into JSON / XLSX / PDF.
To add a report: write a builder, register it in BUILDERS (see Feature Modification Guide)."""
import io
from datetime import date, datetime, time, timedelta, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import (Company, Component, ComponentProcess, Department, Employee, InventoryItem, InventoryTransaction,
                        Machine, MachineDowntime, Order, Process, ProductionLog, Suborder, User)
from app.models import Process, SheetSize
from app.services.performance import OPERATIONAL_ORDER_STATUSES


def _rng(d_from: date | None, d_to: date | None, default_days: int):
    d_to = d_to or date.today()
    d_from = d_from or d_to - timedelta(days=default_days - 1)
    return (datetime.combine(d_from, time.min, tzinfo=timezone.utc),
            datetime.combine(d_to + timedelta(days=1), time.min, tzinfo=timezone.utc), d_from, d_to)


def _log_query(start, end, company_id, department_id):
    q = (select(ProductionLog, ComponentProcess, Component, Suborder, Order, User)
         .join(ComponentProcess, ProductionLog.component_process_id == ComponentProcess.id)
         .join(Component, ComponentProcess.component_id == Component.id)
         .join(Suborder, Component.suborder_id == Suborder.id).join(Order, Suborder.order_id == Order.id)
         .join(User, ProductionLog.user_id == User.id)
         .where(ProductionLog.created_at >= start, ProductionLog.created_at < end))
    if company_id:
        q = q.where(Order.company_id == company_id)
    if department_id:
        q = q.join(Employee, Employee.user_id == User.id).where(Employee.department_id == department_id)
    return q


def production(db, days, label, d_from=None, d_to=None, company_id=None, department_id=None):
    start, end, f, t = _rng(d_from, d_to, days)
    agg = {}
    for log, step, comp, sub, order, user in db.execute(_log_query(start, end, company_id, department_id)).unique():
        key = (log.created_at.date(), step.process.name)
        a = agg.setdefault(key, [0, 0, 0, set()])
        a[0] += log.completed_delta; a[1] += log.rejected_delta; a[2] += log.rework_delta; a[3].add(user.full_name)
    rows = [[str(d), p, a[0], a[1], a[2], ", ".join(sorted(a[3]))] for (d, p), a in sorted(agg.items())]
    return {"title": f"{label} Production Report ({f} to {t})",
            "columns": ["Date", "Stage", "Completed", "Rejected", "Rework", "Employees"], "rows": rows}


def order_completion(db, d_from=None, d_to=None, company_id=None, department_id=None):
    q = select(Order).where(Order.status != "removed").order_by(Order.expected_delivery.nulls_last())
    if company_id:
        q = q.where(Order.company_id == company_id)
    rows = []
    for o in db.scalars(q).unique():
        comps = db.scalars(select(Component).join(Suborder).where(Suborder.order_id == o.id)).unique().all()
        req = sum(max(c.required_qty - c.written_off_qty, 0) for c in comps)
        done = sum(min(c.completed_qty, max(c.required_qty - c.written_off_qty, 0)) for c in comps)
        late = bool(o.expected_delivery and o.status not in ("completed", "cancelled") and o.expected_delivery < date.today())
        rows.append([o.order_number, o.company.name, str(o.expected_delivery or ""), o.status, len(comps), req, done,
                     round(100 * done / req, 1) if req else 0.0, "YES" if late else ""])
    return {"title": "Order Completion Report",
            "columns": ["Order", "Company", "Due", "Status", "Components", "Required", "Completed", "Progress %", "Late"], "rows": rows}


def employee_performance(db, d_from=None, d_to=None, company_id=None, department_id=None):
    start, end, f, t = _rng(d_from, d_to, 30)
    agg = {}
    for log, step, comp, sub, order, user in db.execute(_log_query(start, end, company_id, department_id)).unique():
        a = agg.setdefault(user.id, [user.full_name, 0, 0, 0, 0])
        a[1] += max(log.completed_delta, 0); a[2] += log.rejected_delta; a[3] += log.xp_awarded; a[4] += 1
    rows = [[n, c, r, f"{round(100 * c / (c + r), 1) if c + r else 0}%", xp, k]
            for n, c, r, xp, k in sorted(agg.values(), key=lambda v: -v[1])]
    return {"title": f"Employee Performance ({f} to {t})",
            "columns": ["Employee", "Completed", "Rejected", "Quality", "XP", "Updates"], "rows": rows}


def inventory_consumption(db, d_from=None, d_to=None, company_id=None, department_id=None):
    start, end, f, t = _rng(d_from, d_to, 30)
    q = (select(InventoryItem.name, InventoryItem.thickness_mm, InventoryTransaction.kind,
                func.sum(-InventoryTransaction.qty_delta), func.sum(-InventoryTransaction.weight_delta_kg))
         .join(InventoryTransaction, InventoryTransaction.item_id == InventoryItem.id)
         .where(InventoryTransaction.created_at >= start, InventoryTransaction.created_at < end,
                InventoryTransaction.kind == "consume")
         .group_by(InventoryItem.name, InventoryItem.thickness_mm, InventoryTransaction.kind))
    rows = [[n, str(th or ""), float(q_), float(w)] for n, th, k, q_, w in db.execute(q)]
    return {"title": f"Inventory Consumption ({f} to {t})", "columns": ["Item", "Thickness mm", "Consumed", "Weight kg"], "rows": rows}


def material_wastage(db, d_from=None, d_to=None, company_id=None, department_id=None):
    start, end, f, t = _rng(d_from, d_to, 30)
    q = (select(InventoryItem.name, InventoryTransaction.kind, func.sum(-InventoryTransaction.qty_delta),
                func.sum(-InventoryTransaction.weight_delta_kg))
         .join(InventoryTransaction, InventoryTransaction.item_id == InventoryItem.id)
         .where(InventoryTransaction.created_at >= start, InventoryTransaction.created_at < end,
                InventoryTransaction.kind.in_(["scrap", "damage"]))
         .group_by(InventoryItem.name, InventoryTransaction.kind))
    rows = [[n, k, float(q_), float(w)] for n, k, q_, w in db.execute(q)]
    return {"title": f"Material Wastage ({f} to {t})", "columns": ["Item", "Type", "Quantity", "Weight kg"], "rows": rows}


def machine_downtime(db, d_from=None, d_to=None, company_id=None, department_id=None):
    start, end, f, t = _rng(d_from, d_to, 30)
    rows = []
    for d, m in db.execute(select(MachineDowntime, Machine).join(Machine).where(
            MachineDowntime.started_at >= start, MachineDowntime.started_at < end).order_by(MachineDowntime.started_at)):
        stop = d.ended_at or datetime.now(timezone.utc)
        rows.append([m.name, d.started_at.strftime("%Y-%m-%d %H:%M"), d.ended_at.strftime("%Y-%m-%d %H:%M") if d.ended_at else "ongoing",
                     round((stop - d.started_at).total_seconds() / 3600, 2), d.reason])
    return {"title": f"Machine Downtime ({f} to {t})", "columns": ["Machine", "From", "To", "Hours", "Reason"], "rows": rows}


def delayed_orders(db, d_from=None, d_to=None, company_id=None, department_id=None):
    rep = order_completion(db, company_id=company_id)
    rows = [r for r in rep["rows"] if r[-1] == "YES"]
    return {"title": "Delayed Orders", "columns": rep["columns"], "rows": rows}


# ---------------------------------------------------------------------------------- v2.1 material consumption
# Net sheets used = issued + consumed + scrapped - returned. Record a sheet either as an ISSUE to a department or as
# production CONSUMPTION from a reservation, not both, or it is counted twice (see the Inventory guide).
_USE = {"issue": "Issued", "consume": "Consumed", "scrap": "Scrapped", "return": "Returned"}


def _use_rows(db, start=None, end=None, department_id=None, order_id=None, component_id=None, item_id=None):
    q = (select(InventoryTransaction, InventoryItem).join(InventoryItem, InventoryItem.id == InventoryTransaction.item_id)
         .where(InventoryTransaction.kind.in_(list(_USE))))
    if start is not None:
        q = q.where(InventoryTransaction.created_at >= start, InventoryTransaction.created_at < end)
    if department_id:
        q = q.where(InventoryTransaction.department_id == department_id)
    if order_id:
        q = q.where(InventoryTransaction.order_id == order_id)
    if component_id:
        q = q.where(InventoryTransaction.component_id == component_id)
    if item_id:
        q = q.where(InventoryTransaction.item_id == item_id)
    return db.execute(q).unique().all()


def department_net_sheets(db, item_id, department_id, order_id=None, component_id=None):
    from decimal import Decimal
    net = Decimal(0)
    for tx, _it in _use_rows(db, None, None, department_id, order_id, component_id, item_id):
        net += -tx.qty_delta  # issue/consume/scrap lower stock (+use); a return raises it (-use)
    return net


def _consumption(db, title, by, d_from, d_to, company_id, department_id):
    start, end, f, t = _rng(d_from, d_to, 30)
    sizes = list(db.scalars(select(SheetSize)))
    dep = {d.id: d.name for d in db.scalars(select(Department))}
    orders = {o.id: o.order_number for o in db.scalars(select(Order))}
    comps = {c.id: c.name for c in db.scalars(select(Component))}
    agg: dict[tuple, dict] = {}
    for tx, it in _use_rows(db, start, end, department_id if by == "department" else None):
        if by == "department" and department_id and tx.department_id != department_id:
            continue
        if by in ("order", "component") and tx.order_id is None:
            continue
        if by == "component" and tx.component_id is None:
            continue
        key_label = {"department": dep.get(tx.department_id, "Unassigned"), "order": orders.get(tx.order_id, ""),
                     "component": f"{orders.get(tx.order_id, '')} / {comps.get(tx.component_id, '')}"}[by]
        size = next((s.name for s in sizes if s.length_mm == it.length_mm and s.width_mm == it.width_mm),
                    f"{it.length_mm} x {it.width_mm} mm")
        mat = it.material
        k = (key_label, mat.name if mat else it.name, str(it.thickness_mm or ""), size)
        a = agg.setdefault(k, {"Issued": 0.0, "Consumed": 0.0, "Scrapped": 0.0, "Returned": 0.0, "kg": 0.0})
        qty = abs(float(tx.qty_delta))
        a[_USE[tx.kind]] += qty
        a["kg"] += -float(tx.weight_delta_kg)
    label = {"department": "Department", "order": "Order", "component": "Order / Component"}[by]
    rows = []
    for (kl, mat, th, size), a in sorted(agg.items()):
        net = a["Issued"] + a["Consumed"] + a["Scrapped"] - a["Returned"]
        rows.append([kl, mat, th, size, round(a["Issued"], 3), round(a["Consumed"], 3), round(a["Scrapped"], 3),
                     round(a["Returned"], 3), round(net, 3), round(a["kg"], 3)])
    return {"title": f"{title} ({f} to {t})", "columns": [label, "Material", "Thickness mm", "Sheet size", "Issued", "Consumed",
                                                           "Scrapped", "Returned", "Net sheets", "Net weight kg"], "rows": rows}


def consumption_by_department(db, d_from=None, d_to=None, company_id=None, department_id=None):
    return _consumption(db, "Material Consumption by Department", "department", d_from, d_to, company_id, department_id)


def consumption_by_order(db, d_from=None, d_to=None, company_id=None, department_id=None):
    return _consumption(db, "Material Consumption by Order", "order", d_from, d_to, company_id, department_id)


def consumption_by_component(db, d_from=None, d_to=None, company_id=None, department_id=None):
    return _consumption(db, "Material Consumption by Component", "component", d_from, d_to, company_id, department_id)


def inventory_movement(db, d_from=None, d_to=None, company_id=None, department_id=None):
    start, end, f, t = _rng(d_from, d_to, 30)
    q = (select(InventoryTransaction, InventoryItem).join(InventoryItem, InventoryItem.id == InventoryTransaction.item_id)
         .where(InventoryTransaction.created_at >= start, InventoryTransaction.created_at < end,
                InventoryTransaction.kind.notin_(["reserve", "release"])).order_by(InventoryTransaction.id))
    dep = {d.id: d.name for d in db.scalars(select(Department))}
    rows = [[tx.created_at.strftime("%Y-%m-%d %H:%M"), it.name, tx.kind, float(tx.qty_delta), float(tx.weight_delta_kg),
             float(tx.qty_after), dep.get(tx.department_id, ""), tx.purpose or tx.note, tx.supplier, tx.purchase_reference]
            for tx, it in db.execute(q).unique()]
    return {"title": f"Inventory Movement ({f} to {t})",
            "columns": ["When", "Item", "Type", "Sheets +/-", "Weight kg +/-", "Balance after", "Department", "Purpose / note",
                        "Supplier", "Purchase ref"], "rows": rows}


# ---------------------------------------------------------------------------------- v2.1 production analytics
def department_production(db, d_from=None, d_to=None, company_id=None, department_id=None):
    start, end, f, t = _rng(d_from, d_to, 30)
    dep = {d.id: d.name for d in db.scalars(select(Department))}
    agg: dict[str, list] = {}
    for log, cp, comp, sub, order, user in db.execute(_log_query(start, end, company_id, department_id)).unique():
        emp = user.employee
        name = dep.get(emp.department_id, "No department") if emp else "No department"
        a = agg.setdefault(name, [0, 0, 0, 0])
        a[0] += log.completed_delta
        a[1] += log.rejected_delta
        a[2] += log.rework_delta
        a[3] += 1
    rows = [[k, v[0], v[1], v[2], round(100 * v[1] / (v[0] + v[1]), 1) if v[0] + v[1] > 0 else 0.0, v[3]] for k, v in sorted(agg.items())]
    return {"title": f"Department-wise Production ({f} to {t})",
            "columns": ["Department", "Completed", "Rejected", "Rework", "Rejection %", "Entries"], "rows": rows}


def employee_performance_detail(db, d_from=None, d_to=None, company_id=None, department_id=None):
    """XP is deliberately NOT used. Hours = time between start and completion of the employee's finished tasks (an
    approximation of active working time); estimate = pieces x the stage's std minutes per piece."""
    start, end, f, t = _rng(d_from, d_to, 30)
    dep = {d.id: d.name for d in db.scalars(select(Department))}
    users = [u for u in db.scalars(select(User).where(User.is_active.is_(True))).unique() if u.employee]
    out = []
    for u in users:
        if department_id and u.employee.department_id != department_id:
            continue
        steps = list(db.scalars(select(ComponentProcess).where(ComponentProcess.assigned_user_id == u.id,
                                                               ComponentProcess.is_enabled.is_(True))).unique())
        done = [s for s in steps if s.status == "completed" and s.completed_at and start <= s.completed_at < end]
        pending = [s for s in steps if s.status not in ("completed", "cancelled")]
        logs = list(db.scalars(select(ProductionLog).where(ProductionLog.user_id == u.id, ProductionLog.created_at >= start,
                                                           ProductionLog.created_at < end)))
        good, bad = sum(l.completed_delta for l in logs), sum(l.rejected_delta for l in logs)
        hours = sum((s.completed_at - s.started_at).total_seconds() for s in done if s.started_at) / 3600
        est = sum(float(s.completed_qty) * float(s.process.std_minutes_per_piece) for s in done if s.started_at) / 60
        if not (steps or logs):
            continue
        out.append([u.full_name, dep.get(u.employee.department_id, ""), len(done), len(pending), good, bad,
                    round(100 * bad / (good + bad), 1) if good + bad > 0 else 0.0, round(hours, 1), round(est, 1),
                    round(100 * est / hours, 0) if hours > 0 else None])
    return {"title": f"Employee Performance ({f} to {t})",
            "columns": ["Employee", "Department", "Tasks completed", "Tasks pending", "Pieces produced", "Rejected", "Rejection %",
                        "Hours on completed tasks", "Estimated hours", "Estimate vs actual %"], "rows": sorted(out)}


def bottlenecks(db, d_from=None, d_to=None, company_id=None, department_id=None):
    """Pending work per stage compared with the capacity that can do it. A high task count alone is NOT a verdict:
    backlog is expressed in days of work for the eligible staff (8 h/day per active employee linked to the stage)."""
    from app.services.assignment import eligible_users, step_minutes
    procs = list(db.scalars(select(Process).where(Process.is_enabled.is_(True)).order_by(Process.default_sequence)))
    rows = []
    for p in procs:
        # v4.3: only steps of LIVE orders (open / in progress) count; removed, cancelled and completed orders never do
        steps = [s for s in db.scalars(
            select(ComponentProcess).join(Component, Component.id == ComponentProcess.component_id)
            .join(Suborder, Suborder.id == Component.suborder_id).join(Order, Order.id == Suborder.order_id)
            .where(ComponentProcess.process_id == p.id, ComponentProcess.is_enabled.is_(True),
                   ComponentProcess.status.notin_(("completed", "cancelled")),
                   Component.lifecycle != "cancelled", Order.status.in_(OPERATIONAL_ORDER_STATUSES))).unique()]
        if not steps:
            continue
        mins = sum(step_minutes(s) for s in steps)
        staff = len(eligible_users(db, p.id))
        days = mins / (staff * 480) if staff else None
        rows.append([p.name, len(steps), sum(s.pending_qty for s in steps), round(mins / 60, 1), staff, round(days, 1) if days is not None else None])
    def baseline(me):  # typical backlog of the OTHER stages that have staff (a stage is never compared with itself)
        others = sorted(r[5] for r in rows if r[5] is not None and r is not me)
        return others[len(others) // 2] if others else 0.0
    for r in rows:
        if r[5] is None:
            r.append("No staff linked to this stage")
        else:  # needs at least 2 working days of queued work AND clearly more than the other stages
            r.append("Potential bottleneck" if r[5] >= 2 and r[5] >= 1.5 * max(baseline(r), 0.5) else "Within normal range")
    return {"title": "Production Bottleneck Analysis (current pending work)",
            "columns": ["Stage", "Pending tasks", "Pending pieces", "Estimated hours", "Eligible staff", "Days of work", "Assessment"],
            "rows": sorted(rows, key=lambda r: -(r[5] if r[5] is not None else 1e9))}


def rejection_report(db, d_from=None, d_to=None, company_id=None, department_id=None):
    start, end, f, t = _rng(d_from, d_to, 30)
    rows = []
    for log, cp, comp, sub, order, user in db.execute(_log_query(start, end, company_id, department_id)).unique():
        if log.rejected_delta <= 0 and log.rework_delta <= 0:
            continue
        rows.append([log.created_at.strftime("%Y-%m-%d %H:%M"), order.order_number, comp.name, cp.process.name, user.full_name,
                     log.rejected_delta, log.rework_delta, log.rejection_mode or "-", log.note])
    return {"title": f"Rejection and Rework ({f} to {t})",
            "columns": ["When", "Order", "Component", "Stage", "Responsible", "Rejected", "Rework", "Mode", "Reason / note"], "rows": rows}


def material_shortages(db, d_from=None, d_to=None, company_id=None, department_id=None):
    from app.services.inventory import check_and_reserve
    comps = [c for c in db.scalars(select(Component).join(Suborder).join(Order).where(
        Order.status.in_(["open", "in_progress"]), Component.lifecycle == "active")).unique()
        if c.material_id and c.thickness_mm and c.completed_qty < c.required_qty]
    res = check_and_reserve(db, comps, None, dry_run=True) if comps else {"results": []}
    names = {c.id: c for c in comps}
    rows = []
    for r in res["results"]:
        if r["status"] in ("shortage", "no_stock_item"):
            c = names[r["component_id"]]
            rows.append([c.suborder.order.order_number, c.name, c.material.name, float(c.thickness_mm),
                         float(r["needed"]) if r.get("needed") is not None else None, float(r.get("reserved") or 0),
                         float(r["shortfall"]) if r.get("shortfall") is not None else None,
                         "No stock item for this material/thickness" if r["status"] == "no_stock_item" else "Not enough free sheets"])
    return {"title": "Material Shortages (estimate at 75% nesting yield)",
            "columns": ["Order", "Component", "Material", "Thickness mm", "Sheets needed", "Reservable now", "Shortfall", "Reason"], "rows": rows}


def component_progress(db, d_from=None, d_to=None, company_id=None, department_id=None):
    rows = []
    for c in db.scalars(select(Component).join(Suborder).join(Order).where(Order.status.in_(["open", "in_progress"])).order_by(Order.id, Component.id)).unique():
        eff = max(c.required_qty - c.written_off_qty, 0)
        rows.append([c.suborder.order.order_number, c.suborder.suborder_number, c.part_number, c.name, c.required_qty, c.completed_qty,
                     c.rejected_qty, max(eff - c.completed_qty, 0), round(100 * min(c.completed_qty, eff) / eff, 1) if eff else 100.0,
                     c.lifecycle])
    return {"title": "Component Progress (open orders)", "columns": ["Order", "Sub-order", "Part No", "Component", "Required", "Completed",
                                                                    "Rejected", "Pending", "Progress %", "State"], "rows": rows}


BUILDERS = {
    "daily": lambda db, **k: production(db, 1, "Daily", **k),
    "weekly": lambda db, **k: production(db, 7, "Weekly", **k),
    "monthly": lambda db, **k: production(db, 30, "Monthly", **k),
    "order-completion": order_completion, "employee-performance": employee_performance,
    "inventory-consumption": inventory_consumption, "material-wastage": material_wastage,
    "machine-downtime": machine_downtime, "delayed-orders": delayed_orders,
    "consumption-by-department": consumption_by_department, "consumption-by-order": consumption_by_order,
    "consumption-by-component": consumption_by_component, "inventory-movement": inventory_movement,
    "department-production": department_production, "employee-performance-detail": employee_performance_detail,
    "bottlenecks": bottlenecks, "rejection-report": rejection_report, "material-shortages": material_shortages,
    "component-progress": component_progress,
}


def to_xlsx(rep: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = rep["title"][:31].replace("/", "-")
    ws.append(rep["columns"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rep["rows"]:
        ws.append(r)
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = min(max(len(str(c.value or "")) for c in col) + 2, 50)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_pdf(rep: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24)
    st = getSampleStyleSheet()
    data = [rep["columns"]] + [[str(c) for c in r] for r in rep["rows"]] or [rep["columns"]]
    if not rep["rows"]:
        data.append(["No data for this selection"] + [""] * (len(rep["columns"]) - 1))
    t = Table(data, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#263238")),
                           ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, -1), 8),
                           ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#eceff1")])]))
    doc.build([Paragraph(rep["title"], st["Title"]),
               Paragraph(f"Generated {datetime.now():%Y-%m-%d %H:%M}", st["Normal"]), Spacer(1, 10), t])
    return buf.getvalue()
