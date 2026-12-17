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
from app.services.order_drawings import clean_pdf_name
from app.services.bending import detect_bending_column, normalize_bending, workflow_label

COLUMNS = ["order_number", "company", "suborder_number", "component_name", "quantity", "drawing_number", "material",
           "thickness_mm", "length_mm", "width_mm", "delivery_date", "priority", "order_expected_delivery", "order_priority", "bending", "pdf_name"]
REQUIRED = ["order_number", "company", "suborder_number", "component_name", "quantity"]


def template_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Components"
    ws.append(COLUMNS)
    ws.append(["1003", "Company X", "1003-A", "Bracket 1", 10, "DWG-001", "SS304", 3, 1000, 500, "2026-12-15", 2, "2026-12-20", 2, "Yes", "DWG-001.pdf"])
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


def _bending_col(rows: list[dict]) -> dict:
    """Pick the bending column among the (lower-cased) headers of a flat sheet, by name and by values."""
    headers = list(rows[0].keys()) if rows else []
    return detect_bending_column(headers, [[r.get(h) for h in headers] for r in rows])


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
    bcol = _bending_col(rows)["column"]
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
        if comp_name in companies and not companies[comp_name].is_active:
            errs.append(f"company '{r['company']}' is archived (restore it first)")
        if comp_name and comp_name not in companies and not create_missing_companies:
            errs.append(f"unknown company '{r['company']}' (create it first or enable create_missing_companies)")
        try:
            ddate, odate = _date(r.get("delivery_date")), _date(r.get("order_expected_delivery"))
        except ValueError:
            errs.append("dates must be YYYY-MM-DD")
            ddate = odate = None
        prio = o_prio = 4        # v4.3: lowest priority unless the sheet says otherwise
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
        bend = normalize_bending(r.get(bcol)) if bcol else None
        if bend and bend["status"] == "ambiguous":
            errs.append(f"bending value '{r.get(bcol)}' is not clear (use Yes/No, 1/0 or leave blank)")
        so, on = str(r.get("suborder_number") or ""), str(r.get("order_number") or "")
        if so and sub_to_order.setdefault(so, on) != on:
            errs.append(f"suborder '{so}' appears under two different orders")
        if errs:
            errors += [{"row": n, "error": e} for e in errs]
            continue
        parsed.append(dict(order=on, company=str(r["company"]), sub=so, name=str(r["component_name"]), qty=qty,
                           drawing=str(r.get("drawing_number") or ""), pdf=clean_pdf_name(r.get("pdf_name") or r.get("pdf")), material=mat, th=th, ln=ln, wd=wd,
                           ddate=ddate, prio=prio, odate=odate, oprio=o_prio, bend=bend, rown=n))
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
    preview = [{"row": p["rown"], "part": p["name"], "quantity": p["qty"], "bending_column": bcol,
                "excel_value": p["bend"]["raw"] if p["bend"] else None, "status": p["bend"]["status"] if p["bend"] else "not_required",
                "workflow": workflow_label(bool(p["bend"] and p["bend"]["required"]))} for p in parsed]
    bsum = {"column": bcol, "required": sum(1 for x in preview if x["status"] == "required")}   # kept OUT of `imported` (stable contract)
    if dry_run:
        return {"ok": True, "dry_run": True, "errors": [], "imported": summary, "bending": bsum, "bending_preview": preview}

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
        c = Component(suborder_id=subs[p["sub"]].id, name=p["name"], drawing_number=p["drawing"], pdf_name=p["pdf"],
                      material_id=p["material"].id if p["material"] else None, thickness_mm=p["th"],
                      length_mm=p["ln"], width_mm=p["wd"], required_qty=p["qty"],
                      delivery_date=p["ddate"] or orders[p["order"]].expected_delivery, priority=p["prio"])
        db.add(c)
        db.flush()
        wf.build_default_workflow(db, c, user)
        if p["bend"] is not None:
            wf.set_bending(db, c, bool(p["bend"]["required"]), user, source="excel")
    return {"ok": True, "dry_run": False, "errors": [], "imported": summary, "bending": bsum, "bending_preview": preview}


# =====================================================================================================
# BULK UPDATE of existing orders from Excel/CSV, and export of current orders for editing
# =====================================================================================================
UPDATE_COLUMNS = ["component_id"] + COLUMNS


def export_orders_xlsx(db: Session, order_id: int | None = None) -> bytes:
    """One row per component. Edit the sheet and upload it to 'bulk update'; component_id identifies each row.
    Blank cells on upload mean 'leave unchanged'."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Orders"
    ws.append(UPDATE_COLUMNS)
    q = select(Component).join(Suborder).join(Order).order_by(Order.order_number, Suborder.suborder_number, Component.id)
    if order_id:
        q = q.where(Order.id == order_id)
    for c in db.scalars(q).unique():
        o = c.suborder.order
        ws.append([c.id, o.order_number, o.company.name, c.suborder.suborder_number, c.name, c.required_qty, c.drawing_number,
                   c.material.name if c.material else None, float(c.thickness_mm) if c.thickness_mm is not None else None,
                   float(c.length_mm) if c.length_mm is not None else None, float(c.width_mm) if c.width_mm is not None else None,
                   str(c.delivery_date) if c.delivery_date else None, c.priority,
                   str(o.expected_delivery) if o.expected_delivery else None, o.priority, "Yes" if c.bending_required else "No", c.pdf_name or None])
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = min(max(len(str(x.value or "")) for x in col) + 2, 40)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _blank(v) -> bool:
    return v is None or (isinstance(v, str) and v.strip() == "")


def run_update(db: Session, user: User, filename: str, data: bytes, dry_run: bool = False) -> dict:
    """Validate EVERYTHING first (all-or-nothing), then apply. Matching rules per row:
      1. component_id (if present) must exist and belong to the order; else
      2. (suborder_number + drawing_number) else (suborder_number + component_name);
      no match -> a NEW component is created (needs component_name and quantity).
    Blank cells never overwrite existing values."""
    from app.services.components import apply_component_changes, min_allowed_qty, notify_delivery_changed
    try:
        rows = _rows(filename, data)
    except Exception as e:
        return {"ok": False, "errors": [{"row": 0, "error": f"Cannot read file: {e}"}], "summary": {}}
    if not rows:
        return {"ok": False, "errors": [{"row": 0, "error": "File has no data rows"}], "summary": {}}
    missing = [c for c in ("order_number",) if c not in rows[0]]
    if missing:
        return {"ok": False, "errors": [{"row": 1, "error": f"Missing required column(s): {', '.join(missing)}"}], "summary": {}}

    materials = {m.name.lower(): m for m in db.scalars(select(Material))}
    bcol = _bending_col(rows)["column"]
    errors: list[dict] = []
    ops: list[dict] = []
    order_changes: dict[int, dict] = {}
    seen_components: set[int] = set()
    seen_new: set[tuple] = set()
    for n, r in enumerate(rows, start=2):
        errs: list[str] = []
        on = str(r.get("order_number") or "").strip()
        order = db.scalar(select(Order).where(Order.order_number == on)) if on else None
        if not on:
            errs.append("order_number is required")
        elif not order:
            errs.append(f"order {on} does not exist (use 'import new orders' to create it)")
        if order and not _blank(r.get("company")) and str(r["company"]).strip().lower() != order.company.name.lower():
            errs.append(f"order {on} belongs to company '{order.company.name}', not '{r['company']}'")
        comp = None
        sub_no = "" if _blank(r.get("suborder_number")) else str(r["suborder_number"]).strip()
        cid = None
        if not _blank(r.get("component_id")):
            try:
                cid = int(float(r["component_id"]))
            except (TypeError, ValueError):
                errs.append("component_id must be a number")
        sub = None
        if order and sub_no:
            sub = db.scalar(select(Suborder).where(Suborder.suborder_number == sub_no))
            if sub and sub.order_id != order.id:
                errs.append(f"suborder {sub_no} belongs to a different order")
                sub = None
        if order and cid is not None:
            comp = db.get(Component, cid)
            if not comp or comp.suborder.order_id != order.id:
                errs.append(f"component_id {cid} does not belong to order {on}")
                comp = None
        elif order and sub is not None and not errs:
            drawing, cname = str(r.get("drawing_number") or "").strip(), str(r.get("component_name") or "").strip()
            q = select(Component).where(Component.suborder_id == sub.id)
            if drawing:
                q = q.where(Component.drawing_number == drawing)
            elif cname:
                q = q.where(Component.name == cname)
            else:
                errs.append("give component_id, drawing_number or component_name to identify the component")
                q = None
            if q is not None:
                found = db.scalars(q).unique().all()
                if len(found) > 1:
                    errs.append("more than one component matches; use component_id")
                elif found:
                    comp = found[0]
        elif order and sub is None and cid is None and not sub_no:
            errs.append("suborder_number is required (or give component_id)")

        # fields
        ch: dict = {}
        qty = None
        if not _blank(r.get("quantity")):
            try:
                qty = int(float(r["quantity"]))
                if qty <= 0 or qty != float(r["quantity"]):
                    raise ValueError
                ch["required_qty"] = qty
            except (TypeError, ValueError):
                errs.append("quantity must be a positive whole number")
        if bcol and not _blank(r.get(bcol)):           # blank = unchanged here, like every other cell of an update sheet
            b = normalize_bending(r.get(bcol))
            if b["status"] == "ambiguous":
                errs.append(f"bending value '{r.get(bcol)}' is not clear (use Yes/No, 1/0 or leave blank)")
            else:
                ch["bending_required"] = b["required"]
        if not _blank(r.get("component_name")):
            ch["name"] = str(r["component_name"]).strip()
        if not _blank(r.get("drawing_number")):
            ch["drawing_number"] = str(r["drawing_number"]).strip()
        if not _blank(r.get("pdf_name") or r.get("pdf")):
            ch["pdf_name"] = clean_pdf_name(r.get("pdf_name") or r.get("pdf"))
        if not _blank(r.get("material")):
            m = materials.get(str(r["material"]).strip().lower())
            if m:
                ch["material_id"] = m.id
            else:
                errs.append(f"unknown material '{r['material']}'")
        for col, key in (("thickness_mm", "thickness_mm"), ("length_mm", "length_mm"), ("width_mm", "width_mm")):
            if not _blank(r.get(col)):
                v = _dec(r.get(col), col, errs)
                if v is not None:
                    ch[key] = v
        try:
            if not _blank(r.get("delivery_date")):
                ch["delivery_date"] = _date(r["delivery_date"])
            odate = _date(r.get("order_expected_delivery")) if not _blank(r.get("order_expected_delivery")) else None
        except ValueError:
            errs.append("dates must be YYYY-MM-DD")
            odate = None
        for col, key, target in (("priority", "priority", ch), ("order_priority", "priority", None)):
            if not _blank(r.get(col)):
                try:
                    v = int(float(r[col]))
                    if not 1 <= v <= 4:
                        raise ValueError
                    if target is not None:
                        target[key] = v
                    elif order and v != order.priority:      # unchanged cells (e.g. repeated on every row of an export) are ignored
                        oc = order_changes.setdefault(order.id, {})
                        if oc.get("priority", v) != v:
                            errs.append(f"order {on} has conflicting order_priority values in the file")
                        oc["priority"] = v
                except ValueError:
                    errs.append(f"{col} must be 1-4")
        if order and odate is not None and odate != order.expected_delivery:
            oc = order_changes.setdefault(order.id, {})
            if oc.get("expected_delivery", odate) != odate:
                errs.append(f"order {on} has conflicting order_expected_delivery values in the file")
            oc["expected_delivery"] = odate

        if not errs and order:
            if comp is not None:
                if comp.id in seen_components:
                    errs.append("this component appears twice in the file")
                seen_components.add(comp.id)
                if "required_qty" in ch and ch["required_qty"] < min_allowed_qty(comp):
                    errs.append(f"quantity cannot be below {min_allowed_qty(comp)} (production already recorded)")
                ch = {k: v for k, v in ch.items() if getattr(comp, k) != v}   # bending_required is compared on the component too
                ops.append({"row": n, "action": "update", "comp": comp, "changes": ch})
            else:
                if not sub_no:
                    errs.append("suborder_number is required to add a component")
                elif "name" not in ch or "required_qty" not in ch:
                    errs.append("a new component needs component_name and quantity")
                else:
                    key = (order.id, sub_no, ch.get("drawing_number") or ch["name"])
                    if key in seen_new:
                        errs.append("this new component appears twice in the file")
                    seen_new.add(key)
                    ops.append({"row": n, "action": "create", "order": order, "sub": sub, "sub_no": sub_no, "changes": ch})
        errors += [{"row": n, "error": e} for e in errs]

    if errors:
        return {"ok": False, "errors": errors, "summary": {}}
    changed_ops = [o for o in ops if o["action"] == "create" or o["changes"]]
    preview = [{"row": o["row"], "action": o["action"],
                "component": o["comp"].name if o["action"] == "update" else o["changes"]["name"],
                "changes": {k: str(v) for k, v in o["changes"].items()}} for o in changed_ops[:200]]
    summary = {"components_updated": sum(1 for o in ops if o["action"] == "update" and o["changes"]),
               "components_created": sum(1 for o in ops if o["action"] == "create"),
               "components_unchanged": sum(1 for o in ops if o["action"] == "update" and not o["changes"]),
               "orders_updated": len(order_changes)}
    if dry_run:
        return {"ok": True, "dry_run": True, "errors": [], "summary": summary, "preview": preview}

    for oid, oc in order_changes.items():
        o = db.get(Order, oid)
        old = o.expected_delivery
        for k, v in oc.items():
            setattr(o, k, v)
        if "expected_delivery" in oc and oc["expected_delivery"] != old:
            notify_delivery_changed(db, o, old)
    for op in ops:
        if op["action"] == "update":
            if op["changes"]:
                ch = dict(op["changes"])
                want = ch.pop("bending_required", None)
                if ch:
                    apply_component_changes(db, op["comp"], ch)
                if want is not None:
                    wf.set_bending(db, op["comp"], want, user, source="excel")
            continue
        sub = op["sub"] or db.scalar(select(Suborder).where(Suborder.suborder_number == op["sub_no"]))
        if sub is None:
            sub = Suborder(order_id=op["order"].id, suborder_number=op["sub_no"])
            db.add(sub)
            db.flush()
        ch = op["changes"]
        c = Component(suborder_id=sub.id, name=ch["name"], drawing_number=ch.get("drawing_number", ""), pdf_name=ch.get("pdf_name", ""),
                      material_id=ch.get("material_id"), thickness_mm=ch.get("thickness_mm"), length_mm=ch.get("length_mm"),
                      width_mm=ch.get("width_mm"), required_qty=ch["required_qty"], priority=ch.get("priority", 2),
                      delivery_date=ch.get("delivery_date") or sub.delivery_date or op["order"].expected_delivery)
        db.add(c)
        db.flush()
        wf.build_default_workflow(db, c, user)
        if ch.get("bending_required") is not None:
            wf.set_bending(db, c, ch["bending_required"], user, source="excel")
    return {"ok": True, "dry_run": False, "errors": [], "summary": summary, "preview": preview}
