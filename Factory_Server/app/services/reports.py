"""Report builders. Each returns {"title", "columns", "rows"}; exporters turn that into JSON / XLSX / PDF.
To add a report: write a builder, register it in BUILDERS (see Feature Modification Guide)."""
import io
from datetime import date, datetime, time, timedelta, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import (Company, Component, ComponentProcess, Department, Employee, InventoryItem, InventoryTransaction,
                        Machine, MachineDowntime, Order, Process, ProductionLog, Suborder, User)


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
    q = select(Order).order_by(Order.expected_delivery.nulls_last())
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


BUILDERS = {
    "daily": lambda db, **k: production(db, 1, "Daily", **k),
    "weekly": lambda db, **k: production(db, 7, "Weekly", **k),
    "monthly": lambda db, **k: production(db, 30, "Monthly", **k),
    "order-completion": order_completion, "employee-performance": employee_performance,
    "inventory-consumption": inventory_consumption, "material-wastage": material_wastage,
    "machine-downtime": machine_downtime, "delayed-orders": delayed_orders,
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
