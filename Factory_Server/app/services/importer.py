"""Excel/CSV bulk import of orders -> suborders -> components with full row validation.

One flat sheet; each row = one component. Columns (header names, case-insensitive):
  order_number*, company*, suborder_number*, component_name*, quantity*,
  drawing_number, material, thickness_mm, length_mm, width_mm, delivery_date, priority,
  order_expected_delivery, order_priority
All-or-nothing by default: if ANY row is invalid nothing is written and every error is reported with its row number.
"""
import csv
import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import Company, Component, Material, Order, Suborder, User
from app.services import workflow as wf

COLUMNS = ["order_number", "company", "suborder_number", "component_name", "quantity", "drawing_number", "material",
           "thickness_mm", "length_mm", "width_mm", "delivery_date", "priority", "order_expected_delivery", "order_priority"]
REQUIRED = ["order_number", "company", "suborder_number", "component_name", "quantity"]


def template_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Components"
    ws.append(COLUMNS)
    ws.append(["1003", "Company X", "1003-A", "Bracket 1", 10, "DWG-001", "SS304", 3, 1000, 500, "2026-12-15", 2, "2026-12-20", 2])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _rows(filename: str, data: bytes) -> list[dict]:
    if filename.lower().endswith(".csv"):
        text = data.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        raw = [dict(r) for r in reader]
    else:
        ws = load_workbook(io.BytesIO(data), read_only=True, data_only=True).active
        it = ws.iter_rows(values_only=True)
        header = next(it, None) or []
        raw = [dict(zip(header, r)) for r in it if any(v is not None and str(v).strip() != "" for v in r)]
    return [{(str(k).strip().lower() if k else ""): (v.strip() if isinstance(v, str) else v) for k, v in r.items()} for r in raw]


def _date(v):
    if v in (None, ""):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return datetime.strptime(str(v).strip(), "%Y-%m-%d").date()


def _dec(v, name, errs, positive=True):
    if v in (None, ""):
        return None
    try:
        d = Decimal(str(v))
        if positive and d <= 0:
            raise InvalidOperation
        return d
    except InvalidOperation:
        errs.append(f"{name} must be a positive number")


def run_import(db: Session, user: User, filename: str, data: bytes, dry_run: bool = False,
               create_missing_companies: bool = False) -> dict:
    try:
        rows = _rows(filename, data)
    except Exception as e:
        return {"ok": False, "errors": [{"row": 0, "error": f"Cannot read file: {e}"}], "imported": {}}
    if not rows:
        return {"ok": False, "errors": [{"row": 0, "error": "File has no data rows"}], "imported": {}}
    missing = [c for c in REQUIRED if c not in rows[0]]
    if missing:
        return {"ok": False, "errors": [{"row": 1, "error": f"Missing required column(s): {', '.join(missing)}"}], "imported": {}}

    materials = {m.name.lower(): m for m in db.scalars(select(Material))}
    companies = {c.name.lower(): c for c in db.scalars(select(Company))}
    errors, parsed = [], []
    sub_to_order: dict[str, str] = {}
    for n, r in enumerate(rows, start=2):  # row 1 is the header
        errs = []
        for c in REQUIRED:
            if r.get(c) in (None, ""):
                errs.append(f"{c} is required")
        qty = None
        try:
            qty = int(float(r.get("quantity"))) if r.get("quantity") not in (None, "") else None
            if qty is not None and (qty <= 0 or qty != float(r["quantity"])):
                errs.append("quantity must be a positive whole number")
        except (TypeError, ValueError):
            errs.append("quantity must be a positive whole number")
        mat = None
        if r.get("material"):
            mat = materials.get(str(r["material"]).lower())
            if not mat:
                errs.append(f"unknown material '{r['material']}' (create it first)")
        comp_name = str(r.get("company") or "").lower()
        if comp_name and comp_name not in companies and not create_missing_companies:
            errs.append(f"unknown company '{r['company']}' (create it first or enable create_missing_companies)")
        try:
            ddate, odate = _date(r.get("delivery_date")), _date(r.get("order_expected_delivery"))
        except ValueError:
            errs.append("dates must be YYYY-MM-DD")
            ddate = odate = None
        prio = o_prio = 2
        for key in ("priority", "order_priority"):
            if r.get(key) not in (None, ""):
                try:
                    v = int(float(r[key]))
                    if not 1 <= v <= 4:
                        raise ValueError
                    prio, o_prio = (v, o_prio) if key == "priority" else (prio, v)
                except ValueError:
                    errs.append(f"{key} must be 1-4")
        th, ln, wd = (_dec(r.get(k), k, errs) for k in ("thickness_mm", "length_mm", "width_mm"))
        so, on = str(r.get("suborder_number") or ""), str(r.get("order_number") or "")
        if so and sub_to_order.setdefault(so, on) != on:
            errs.append(f"suborder '{so}' appears under two different orders")
        if errs:
            errors += [{"row": n, "error": e} for e in errs]
            continue
        parsed.append(dict(order=on, company=str(r["company"]), sub=so, name=str(r["component_name"]), qty=qty,
                           drawing=str(r.get("drawing_number") or ""), material=mat, th=th, ln=ln, wd=wd,
                           ddate=ddate, prio=prio, odate=odate, oprio=o_prio))
    # conflicts with data already in the database
    for on in {p["order"] for p in parsed}:
        if db.scalar(select(Order.id).where(Order.order_number == on)):
            errors.append({"row": 0, "error": f"order {on} already exists"})
    for so in {p["sub"] for p in parsed}:
        if db.scalar(select(Suborder.id).where(Suborder.suborder_number == so)):
            errors.append({"row": 0, "error": f"suborder {so} already exists"})
    if errors:
        return {"ok": False, "errors": errors, "imported": {}}
    summary = {"orders": len({p["order"] for p in parsed}), "suborders": len({p["sub"] for p in parsed}),
               "components": len(parsed)}
    if dry_run:
        return {"ok": True, "dry_run": True, "errors": [], "imported": summary}

    orders: dict[str, Order] = {}
    subs: dict[str, Suborder] = {}
    for p in parsed:
        co = companies.get(p["company"].lower())
        if not co:
            co = Company(name=p["company"])
            db.add(co)
            db.flush()
            companies[p["company"].lower()] = co
        if p["order"] not in orders:
            o = Order(order_number=p["order"], company_id=co.id, expected_delivery=p["odate"], priority=p["oprio"])
            db.add(o)
            db.flush()
            orders[p["order"]] = o
        if p["sub"] not in subs:
            s = Suborder(order_id=orders[p["order"]].id, suborder_number=p["sub"], priority=p["prio"])
            db.add(s)
            db.flush()
            subs[p["sub"]] = s
        c = Component(suborder_id=subs[p["sub"]].id, name=p["name"], drawing_number=p["drawing"],
                      material_id=p["material"].id if p["material"] else None, thickness_mm=p["th"],
                      length_mm=p["ln"], width_mm=p["wd"], required_qty=p["qty"],
                      delivery_date=p["ddate"] or orders[p["order"]].expected_delivery, priority=p["prio"])
        db.add(c)
        db.flush()
        wf.build_default_workflow(db, c, user)
    return {"ok": True, "dry_run": False, "errors": [], "imported": summary}
