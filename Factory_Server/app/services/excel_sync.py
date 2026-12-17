"""Intelligent Excel synchronisation: upload -> PREVIEW (nothing written) -> admin decisions -> APPLY (one transaction).

Identity / matching (never by similar names alone):
  1. the internal Component ID column (`component_id`), if present and valid for this order;
  2. customer PART NUMBER inside the same order + sub-order;
  3. optional explicit rule "drawing_name": drawing number + exact name in the same sub-order (off unless enabled);
  anything that cannot be matched safely is flagged AMBIGUOUS for a human decision, never auto-merged.
Blank cells on an existing component mean "leave unchanged". Completed production is never reset.
"""
import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from fastapi import HTTPException
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.models import (Company, Component, ComponentProcess, ComponentRevision, ExcelImportChange, ExcelImportSession,
                        InventoryTransaction, Material, MaterialReservation, Order, SheetSize, Suborder, User)
from app.services import components as comps_svc
from app.services import inventory as inv
from app.services import sheets as sh
from app.services import workflow as wf
from app.services.bending import BENDING_SYNONYMS, detect_bending_column, normalize_bending, workflow_label
from app.services.audit import audit
from app.services.production import recompute_component, recompute_order_status

D = Decimal
MAX_BYTES = 10 * 1024 * 1024
FIELD_LABELS = {
    "order_number": "Order Number", "suborder_number": "Sub-order Number", "part_number": "Part Number",
    "part_name": "Part Name", "description": "Description", "quantity": "Quantity", "material": "Material",
    "grade": "Grade", "thickness": "Thickness", "sheet_size": "Sheet Size", "drawing_number": "Drawing Number",
    "drawing_revision": "Drawing Revision", "component_id": "Component ID", "company": "Company", "bending": "Bending",
    "pdf_name": "PDF Name"}
REQUIRED = ["order_number", "suborder_number", "part_name", "quantity"]
SYNONYMS = {
    "order_number": ["ordernumber", "orderno", "order", "ordernum", "ponumber", "pono", "po"],
    "suborder_number": ["subordernumber", "suborderno", "suborder", "subordernum", "lot", "lotnumber", "batch"],
    "part_number": ["partnumber", "partno", "partnum", "customerpartnumber", "customerpart", "partcode", "itemcode", "pn", "custpartno",
                    "custpartnumber", "customerpartno", "custpart", "custpn"],
    "part_name": ["partname", "name", "componentname", "component", "itemname", "item", "partdescription", "description", "desc",
                  "itemdescription"],
    "description": ["remark", "remarks", "notes", "note", "comments"],
    "quantity": ["quantity", "qty", "requiredqty", "requiredquantity", "nos", "pcs"],
    "material": ["material", "materialtype", "mat", "moc", "materialofconstruction"],
    "grade": ["grade", "materialgrade"],
    "thickness": ["thickness", "thicknessmm", "thk", "thick", "gauge"],
    "sheet_size": ["sheetsize", "size", "sheet", "platesize"],
    "drawing_number": ["drawingnumber", "drawingno", "drgno", "drawing", "dwgno", "dwg", "drg", "drgnumber", "drawingnum"],
    "pdf_name": ["pdfname", "pdf", "pdffile", "pdffilename", "drawingpdf", "drawingfile", "drawingfilename", "drgpdf", "pdfnumber"],
    "drawing_revision": ["drawingrevision", "revision", "rev", "drgrev", "revno"],
    "component_id": ["componentid", "internalid", "internalcomponentid", "tantraid"],
    "company": ["company", "customer", "client", "customername"],
    "bending": BENDING_SYNONYMS}
SPEC_FIELDS = ("material", "grade", "thickness", "sheet_size")
OPTIONS_DEFAULT = {"match_rules": ["id", "part_number"], "detect_missing": True, "missing_scope": "suborders_in_file"}


def norm(x) -> str:
    return "".join(ch for ch in str(x or "").lower() if ch.isalnum())


# ------------------------------------------------------------------------------------------ reading files
def _all_synonyms() -> set:
    return {x for v in SYNONYMS.values() for x in v}


def read_table(filename: str, data: bytes) -> tuple[list[str], list[tuple[int, list]], dict, int]:
    """-> (headers, [(excel_row_number, values)], meta, header_row). Supports .xlsx, .xls and .csv.
    Real customer sheets have title lines above the table ("Project : 9082", "Annexure : F-528/26-27", "Date : ...").
    The header row is the first row (within the top 40) that looks most like a header; the lines above it are scanned
    for `label : value` pairs and returned as `meta` (used to find the order number)."""
    name = filename.lower()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Import file larger than 10 MB")
    try:
        if name.endswith(".csv"):
            rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
        elif name.endswith(".xls"):
            import xlrd
            ws = xlrd.open_workbook(file_contents=data).sheet_by_index(0)
            rows = [[c.value if c.ctype != xlrd.XL_CELL_EMPTY else None for c in ws.row(i)] for i in range(ws.nrows)]
        elif name.endswith(".xlsx"):
            ws = load_workbook(io.BytesIO(data), read_only=True, data_only=True).active
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
        else:
            raise HTTPException(415, "Upload an .xlsx, .xls or .csv file")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(422, f"Cannot read the file: {e}")
    if not rows:
        raise HTTPException(422, "The file is empty")
    syn = _all_synonyms()
    best, best_score = 0, 0
    for i, r in enumerate(rows[:40]):
        score = len({norm(c) for c in r if c is not None and norm(c) in syn})
        if score > best_score:
            best, best_score = i, score
    if best_score < 2:  # nothing looks like a header: fall back to the first row (the mapping step will complain)
        best = 0
    meta: dict[str, str] = {}
    for r in rows[:best]:
        for c in r:
            if isinstance(c, str) and ":" in c:
                k, v = c.split(":", 1)
                if norm(k) and v.strip():
                    meta[norm(k)] = v.strip()
    headers = [str(h).strip() if h is not None else "" for h in rows[best]]
    body = [(i, r) for i, r in enumerate(rows[best + 1:], start=best + 2) if any(v is not None and str(v).strip() != "" for v in r)]
    return headers, body, meta, best + 1


def meta_order_number(meta: dict) -> str:
    for k in ("project", "projectno", "projectnumber", "ordernumber", "orderno", "order", "pono", "ponumber", "po", "jobno", "job"):
        if meta.get(k):
            return meta[k]
    return ""


def detect_bending(headers: list[str], body: list[tuple[int, list]] | None = None) -> dict:
    """Which column says whether a part needs bending (see services/bending.py). Looks at header names AND at the values."""
    return detect_bending_column(headers, body or [])


def suggest_mapping(headers: list[str], body: list[tuple[int, list]] | None = None) -> dict[str, str | None]:
    """canonical field -> the file's header that most likely holds it (None when nothing fits). Synonyms are tried in
    priority order, so an explicit 'Part Name' wins over a generic 'Description'."""
    out, used = {}, set()
    for canon, syns in SYNONYMS.items():
        pick = None
        for syn in syns:
            pick = next((h for h in headers if h and h not in used and norm(h) == syn), None)
            if pick:
                break
        out[canon] = pick
        if pick:
            used.add(pick)
    if not out["description"]:  # a 'Description' column that was not needed as the part name is the description
        out["description"] = next((h for h in headers if h and h not in used and norm(h) == "description"), None)
    # bending: any customer wording ("Bend Required", "Bending Y/N" ...); a bend-angle / radius column is refused by its values
    out["bending"] = detect_bending(headers, body)["column"]
    return out


def template_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Components"
    cols = ["Order Number", "Sub-order Number", "Part Number", "Part Name", "Description", "Quantity", "Material", "Grade",
            "Thickness", "Sheet Size", "Drawing Number", "Drawing Revision", "Component ID", "Company", "Bending", "PDF Name"]
    ws.append(cols)
    ws.append(["105", "105-A", "P001", "Main Body", "Cabinet main body", 10, "SS", "304", 2, "4 x 8", "DWG-105-01", "A", None, "Company X", "Yes", "DWG-105-01.pdf"])
    ws.append(["105", "105-A", "P002", "Side Panel", "", 20, "MS", "Standard", 1.5, "5 x 10", "DWG-105-02", "B", None, "Company X", "No", "DWG-105-02.pdf"])
    notes = wb.create_sheet("Instructions")
    for line in ["Order Number, Sub-order Number, Part Name and Quantity are required. One order per file.",
                 "Part Number is the customer's part number: it is how re-uploaded revisions find the same component.",
                 "Component ID is optional; leave it blank unless you exported the sheet from Factory Tantra.",
                 "Material = SS / MS / Aluminium / Copper / Brass / GI (or a custom material). Grade = 304 / 316 / Standard ...",
                 "Thickness in mm. Sheet Size: 4 x 8 or 5 x 10 (feet), or custom millimetres such as 1000 x 2000.",
                 "Blank cells on an existing component mean 'leave unchanged'.",
                 "Company is only needed when the order does not exist yet.",
                 "PDF Name (optional): the drawing file of the part, e.g. DWG-105-01.pdf (the .pdf, capitals and spaces do not matter). The order's drawing folder is searched for it.",
                 "Bending (optional): Yes / Y / 1 / Bend = bending needed; No / N / 0 / blank = not needed. Any heading like Bend Required or Bending Y/N works."]:
        notes.append([line])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------------------------------ value parsing
def parse_size(db: Session, text) -> tuple[Decimal, Decimal]:
    """'4 x 8', '4×8 ft', '5x10' -> feet; '1000 x 2000 mm' -> millimetres. Returned long side first, in mm."""
    s = str(text).lower().replace("×", "x").replace("*", "x").replace("ft", "").replace("feet", "").replace("mm", "").strip()
    parts = [p.strip() for p in s.split("x")]
    if len(parts) != 2:
        raise ValueError(f"unreadable sheet size '{text}' (use 4 x 8, 5 x 10 or custom millimetres like 1000 x 2000)")
    try:
        a, b = D(parts[0]), D(parts[1])
    except InvalidOperation:
        raise ValueError(f"unreadable sheet size '{text}'")
    if a <= 0 or b <= 0:
        raise ValueError("sheet size must be positive")
    unit = D("304.8") if max(a, b) <= 50 and "mm" not in str(text).lower() else D(1)
    l, w = max(a, b) * unit, min(a, b) * unit
    for sz in db.scalars(select(SheetSize)):  # snap to a named size when within 0.5 mm
        if abs(sz.length_mm - l) <= D("0.5") and abs(sz.width_mm - w) <= D("0.5"):
            return sz.length_mm, sz.width_mm
    return l.quantize(D("0.01")), w.quantize(D("0.01"))


def resolve_material(mats: list[Material], mat_text, grade_text) -> Material:
    mat_text, grade_text = str(mat_text or "").strip(), str(grade_text or "").strip()
    if grade_text:
        hit = [m for m in mats if norm(m.family or m.name) == norm(mat_text) and norm(m.grade) == norm(grade_text)]
        if not hit:  # e.g. Material "SS", Grade "Standard" for a single-grade family, or a custom material name
            hit = [m for m in mats if norm(m.name) == norm(mat_text + grade_text)]
        if len(hit) == 1:
            return hit[0]
        raise ValueError(f"unknown material/grade '{mat_text} {grade_text}' (configure it under materials first)")
    hit = [m for m in mats if norm(m.name) == norm(mat_text) or (m.family and norm(m.family + m.grade) == norm(mat_text))]
    if len(hit) == 1:
        return hit[0]
    fam = [m for m in mats if norm(m.family or m.name) == norm(mat_text)]
    if len(fam) == 1:
        return fam[0]
    if len(fam) > 1:
        raise ValueError(f"grade required for {mat_text}: " + ", ".join(m.grade for m in fam))
    raise ValueError(f"unknown material '{mat_text}' (configure it under materials first)")


def parse_rows(db: Session, headers: list[str], body: list[tuple[int, list]], mapping: dict, defaults: dict | None = None) -> list[dict]:
    mats = list(db.scalars(select(Material).where(Material.is_active.is_(True))))
    idx = {}
    for canon, h in mapping.items():
        if h:
            if h not in headers:
                raise HTTPException(422, f"Mapped column '{h}' is not in the file")
            idx[canon] = headers.index(h)
    defaults = defaults or {}
    # Order and sub-order may come from the sheet header ("Project : 9082") / the upload form instead of a column.
    need = [f for f in REQUIRED if not (f == "order_number" and defaults.get("order")) and
            not (f == "suborder_number" and (defaults.get("order") or defaults.get("sub")))]
    missing = [FIELD_LABELS[f] for f in need if f not in idx]
    if missing:
        hint = (" The order number was not found in a column or in the sheet's title lines (e.g. 'Project : 9082'): "
                "type it into the Order Number field when uploading.") if "Order Number" in missing else ""
        raise HTTPException(422, "Required column(s) not found or not mapped: " + ", ".join(missing) + "." + hint)
    out = []
    for rn, vals in body:
        def cell(f):
            if f not in idx or idx[f] >= len(vals):
                return None
            v = vals[idx[f]]
            if isinstance(v, str):
                v = v.strip()
            return None if v in (None, "") else v
        errs: list[str] = []
        r = {"row": rn, "errors": errs}
        for f in need:
            if cell(f) is None:
                errs.append(f"{FIELD_LABELS[f]} is required")
        if not r.get("order") and not cell("order_number") and not defaults.get("order"):
            errs.append("Order Number is required")
        r["order"] = str(cell("order_number") or defaults.get("order") or "").strip()
        r["sub"] = str(cell("suborder_number") or defaults.get("sub") or (f"{r['order']}-1" if r["order"] else "")).strip()
        # No part-number column (typical for customer annexures): the DRAWING NUMBER is the part's identity.
        pn_src = "part_number" if "part_number" in idx else "drawing_number"
        r["part_number"] = str(cell(pn_src) or "").strip()
        r["name"] = str(cell("part_name") or "").strip()
        for f, k in (("description", "description"), ("drawing_number", "drawing_number"), ("drawing_revision", "drawing_revision"),
                     ("company", "company")):
            v = cell(f)
            if v is not None:
                r[k] = str(v).strip()
        if cell("pdf_name") is not None:        # V4.2: the drawing file named in the sheet ("pdf name" / "pdf" column)
            from app.services.order_drawings import clean_pdf_name
            r["pdf_name"] = clean_pdf_name(cell("pdf_name"))
        if isinstance(cell("order_number"), float) and float(cell("order_number")).is_integer():
            r["order"] = str(int(cell("order_number")))
        if cell("component_id") is not None:
            try:
                r["component_id"] = int(float(cell("component_id")))
            except (TypeError, ValueError):
                errs.append("Component ID must be a whole number")
        q = cell("quantity")
        if q is not None:
            try:
                qf = float(q)
                if qf <= 0 or qf != int(qf):
                    raise ValueError
                r["qty"] = int(qf)
            except (TypeError, ValueError):
                errs.append("Quantity must be a positive whole number")
        if "bending" in idx:        # v3.1: per-part bending decision straight from the sheet; unclear values are flagged, never guessed
            raw = cell("bending")
            b = normalize_bending(raw)
            r["bending"] = {"raw": "" if raw is None else str(raw), "status": b["status"], "blank": b["blank"]}
            if b["required"] is not None:
                r["bending_required"] = b["required"]
        elif defaults.get("bending_default") in ("all", "none"):
            # v3.1: the sheet has NO bending column and the user explicitly chose what that means for new parts
            req = defaults["bending_default"] == "all"
            r["bending"] = {"raw": "", "status": "required" if req else "not_required", "blank": False, "from_default": True}
            r["bending_required"] = req
        mat = None
        if cell("material") is not None or cell("grade") is not None:
            try:
                if cell("material") is None:
                    raise ValueError("Grade given without Material")
                mat = resolve_material(mats, cell("material"), cell("grade"))
                r["material_id"] = mat.id
            except ValueError as e:
                errs.append(str(e))
        if cell("thickness") is not None:
            try:
                t = D(str(cell("thickness")))
                if t <= 0:
                    raise InvalidOperation
                if mat:
                    sh.check_thickness(mat, t)
                r["thickness"] = str(t.quantize(D("0.01")))
            except InvalidOperation:
                errs.append("Thickness must be a positive number (mm)")
            except HTTPException as e:
                errs.append(str(e.detail))
        if cell("sheet_size") is not None:
            try:
                l, w = parse_size(db, cell("sheet_size"))
                r["sheet_len"], r["sheet_wid"] = str(l), str(w)
            except ValueError as e:
                errs.append(str(e))
        out.append(r)
    return out


# ------------------------------------------------------------------------------------------ comparison
def snapshot(c: Component) -> dict:
    return {"name": c.name, "description": c.description, "required_qty": c.required_qty, "material_id": c.material_id,
            "thickness_mm": str(c.thickness_mm) if c.thickness_mm is not None else None,
            "sheet_len": str(c.sheet_length_mm) if c.sheet_length_mm is not None else None,
            "sheet_wid": str(c.sheet_width_mm) if c.sheet_width_mm is not None else None,
            "drawing_number": c.drawing_number, "drawing_revision": c.drawing_revision, "pdf_name": c.pdf_name, "part_number": c.part_number,
            "suborder": c.suborder.suborder_number, "lifecycle": c.lifecycle, "bending_required": c.bending_required}


def base_hash(c: Component) -> str:
    """Fingerprint of everything the preview relied on; if it changes before approval, the preview is stale."""
    s = snapshot(c) | {"completed": [(s.id, s.completed_qty, s.rejected_qty, s.status) for s in c.steps]}
    return hashlib.sha256(json.dumps(s, sort_keys=True, default=str).encode()).hexdigest()[:20]


def _mname(db, mid):
    if mid is None:
        return None
    m = db.get(Material, mid)
    return {"family": m.family or m.name, "grade": m.grade, "name": m.name} if m else None


def spec_text(db: Session, c_or_row: dict) -> str:
    m = _mname(db, c_or_row.get("material_id"))
    parts = []
    if m:
        parts.append(m["name"])
    if c_or_row.get("thickness_mm") or c_or_row.get("thickness"):
        parts.append(f"{c_or_row.get('thickness_mm') or c_or_row.get('thickness')}mm")
    return " ".join(parts) or "-"


def diff_row(db: Session, c: Component, r: dict) -> dict:
    """{kind: {"old","new"}} for the fields present (non-blank) in the Excel row."""
    d = {}
    if "qty" in r and r["qty"] != c.required_qty:
        d["quantity"] = {"old": c.required_qty, "new": r["qty"]}
    if "material_id" in r and r["material_id"] != c.material_id:
        old, new = _mname(db, c.material_id), _mname(db, r["material_id"])
        kind = "grade" if old and new and old["family"].lower() == new["family"].lower() else "material"
        d[kind] = {"old": old["name"] if old else None, "new": new["name"]}
    if "thickness" in r and (c.thickness_mm is None or D(r["thickness"]) != c.thickness_mm):
        d["thickness"] = {"old": str(c.thickness_mm) if c.thickness_mm is not None else None, "new": r["thickness"]}
    if "sheet_len" in r and (c.sheet_length_mm != D(r["sheet_len"]) or c.sheet_width_mm != D(r["sheet_wid"])):
        d["sheet_size"] = {"old": f"{c.sheet_length_mm} x {c.sheet_width_mm}" if c.sheet_length_mm else None,
                           "new": f"{r['sheet_len']} x {r['sheet_wid']}"}
    for k, attr, kind in (("drawing_number", "drawing_number", "drawing"), ("drawing_revision", "drawing_revision", "drawing"),
                          ("pdf_name", "pdf_name", "drawing")):
        if k in r and r[k] != getattr(c, attr):
            d.setdefault(kind, {"old": f"{c.drawing_number} rev {c.drawing_revision}".strip() + (f" pdf {c.pdf_name}" if c.pdf_name else ""), "new": None})
            d[kind]["new"] = (f"{r.get('drawing_number', c.drawing_number)} rev {r.get('drawing_revision', c.drawing_revision)}".strip()
                              + (f" pdf {r.get('pdf_name', c.pdf_name)}" if r.get("pdf_name", c.pdf_name) else ""))
    if r["name"] and r["name"] != c.name:
        d["name"] = {"old": c.name, "new": r["name"]}
    if "description" in r and r["description"] != c.description:
        d["description"] = {"old": c.description, "new": r["description"]}
    if r["part_number"] and r["part_number"] != c.part_number:
        d["part_number"] = {"old": c.part_number, "new": r["part_number"]}
    if r["sub"] and r["sub"] != c.suborder.suborder_number:
        d["suborder"] = {"old": c.suborder.suborder_number, "new": r["sub"]}
    b = r.get("bending") or {}
    # v3.1 rule: in a sheet that HAS a bending column an empty cell means "bending NOT required" (same as No / 0). A choice made
    # for a sheet without the column (from_default) only applies to NEW parts, never to parts that already exist.
    if "bending_required" in r and not b.get("from_default") and r["bending_required"] != c.bending_required:
        if not r["bending_required"] and bending_started(c):
            pass        # never switch off a bending step that is already under way; _compare explains why
        else:
            d["bending"] = {"old": workflow_label(c.bending_required), "new": workflow_label(r["bending_required"])}
    return d


def bending_started(c: Component) -> bool:
    return any(s.is_enabled and wf._is_bending_step(s) and wf.has_production(s) for s in c.steps)


def manufacturing_state(db: Session, c: Component) -> dict:
    started = [s for s in c.steps if s.is_enabled and (s.completed_qty > 0 or s.started_at or s.status in ("in_progress", "partially_completed"))]
    issued = db.scalar(select(func.count()).select_from(InventoryTransaction).where(
        InventoryTransaction.component_id == c.id, InventoryTransaction.kind.in_(("issue", "consume", "scrap")))) or 0
    issued += db.scalar(select(func.count()).select_from(MaterialReservation).where(
        MaterialReservation.component_id == c.id, MaterialReservation.consumed > 0)) or 0
    reserved = db.scalar(select(func.count()).select_from(MaterialReservation).where(
        MaterialReservation.component_id == c.id, MaterialReservation.status == "active")) or 0
    return {"started": [s.process.name for s in started], "material_issued": issued > 0, "reserved": reserved > 0}


# ------------------------------------------------------------------------------------------ analysis
def analyse(db: Session, rows: list[dict], options: dict, default_company_id: int | None = None) -> tuple[dict, list[dict]]:
    """Pure comparison against the database. Returns (header info, change dicts). Writes nothing."""
    opts = OPTIONS_DEFAULT | (options or {})
    order_nums = {r["order"] for r in rows if r["order"]}
    changes: list[dict] = []
    info = {"order_number": next(iter(order_nums), ""), "order_exists": False, "errors": []}
    if len(order_nums) != 1:
        info["errors"].append("The file must contain exactly one Order Number " +
                              (f"(found: {', '.join(sorted(order_nums))}) - split it per order" if order_nums else ""))
        return info, [dict(category="error", row_no=r["row"], part_number=r["part_number"], name=r["name"], data=r, errors=r["errors"])
                      for r in rows if r["errors"]]
    on = next(iter(order_nums))
    order = db.scalar(select(Order).where(Order.order_number == on))
    info["order_exists"] = order is not None
    existing: list[Component] = []
    if order:
        existing = list(db.scalars(select(Component).join(Suborder).where(Suborder.order_id == order.id).order_by(Component.id)).unique())
    elif not (default_company_id or any(r.get("company") for r in rows)):
        info["errors"].append(f"Order {on} does not exist: add a Company column (or choose a company) to create it")
    by_id = {c.id: c for c in existing}
    sub_cache: dict[str, Suborder | None] = {}

    def sub_of(num):
        if num not in sub_cache:
            sub_cache[num] = db.scalar(select(Suborder).where(Suborder.suborder_number == num))
        return sub_cache[num]
    matched: dict[int, int] = {}
    seen_keys: dict[tuple, int] = {}
    for r in rows:
        ch = dict(row_no=r["row"], part_number=r["part_number"], name=r["name"], data={k: v for k, v in r.items() if k not in ("errors", "row")},
                  diffs={}, warnings=[], errors=list(r["errors"]), needs_decision=False, options=[], component_id=None, category="new")
        changes.append(ch)
        if ch["errors"]:
            ch["category"] = "error"
            continue
        so = sub_of(r["sub"])
        if so and order and so.order_id != order.id or (so and not order):
            ch["errors"].append(f"Sub-order {r['sub']} belongs to a different order")
            ch["category"] = "error"
            continue
        key = ("id", r["component_id"]) if r.get("component_id") else ("pn", norm(r["sub"]), norm(r["part_number"])) if r["part_number"] \
            else ("nm", norm(r["sub"]), norm(r["name"]), norm(r.get("drawing_number")))
        if key in seen_keys:
            ch["category"] = "duplicate"
            ch["errors"].append(f"Duplicate of Excel row {seen_keys[key]} (same {'component' if key[0] == 'id' else 'part number' if key[0] == 'pn' else 'name and drawing'})")
            continue
        seen_keys[key] = r["row"]
        comp, cands = None, []
        if r.get("component_id"):
            comp = by_id.get(r["component_id"])
            if not comp:
                ch["errors"].append(f"Component ID {r['component_id']} does not exist in order {on}")
                ch["category"] = "error"
                continue
        elif r["part_number"]:
            cands = [c for c in existing if norm(c.part_number) == norm(r["part_number"]) and c.suborder.suborder_number == r["sub"]]
            if len(cands) == 1:
                comp = cands[0]
            elif len(cands) > 1:
                ch.update(category="ambiguous", needs_decision=True, options=["skip"] + [f"link:{c.id}" for c in cands])
                ch["warnings"].append(f"Part number {r['part_number']} matches {len(cands)} existing components - choose one")
                continue
            else:
                elsewhere = [c for c in existing if norm(c.part_number) == norm(r["part_number"])]
                if elsewhere:
                    ch.update(category="ambiguous", needs_decision=True, options=["skip", "new"] + [f"link:{c.id}" for c in elsewhere])
                    ch["warnings"].append(f"Part number {r['part_number']} exists in sub-order "
                                          f"{elsewhere[0].suborder.suborder_number}, not {r['sub']} - move it, or add a new component?")
                    continue
        elif "drawing_name" in opts["match_rules"] and r.get("drawing_number"):
            cands = [c for c in existing if c.suborder.suborder_number == r["sub"] and norm(c.drawing_number) == norm(r["drawing_number"])
                     and norm(c.name) == norm(r["name"])]
            if len(cands) == 1:
                comp = cands[0]
        if comp is None and not r["part_number"] and not r.get("component_id"):
            similar = [c for c in existing if c.suborder.suborder_number == r["sub"] and norm(c.name) == norm(r["name"])]
            if similar:
                ch.update(category="ambiguous", needs_decision=True, options=["skip", "new"] + [f"link:{c.id}" for c in similar])
                ch["warnings"].append("No part number: a component with this name already exists. Name alone is never used to merge - choose.")
                continue
        if comp is None:
            if "material_id" not in r:
                ch["warnings"].append("No material given: stock cannot be reserved for this component until one is set")
            elif "thickness" not in r:
                ch["warnings"].append("No thickness given: material reservation / stock check is skipped until the thickness is set")
            _flag_unclear_bending(ch, r)
            continue  # category stays 'new'
        if comp.id in matched:
            ch["category"] = "duplicate"
            ch["errors"].append(f"Matches the same component as Excel row {matched[comp.id]}")
            continue
        matched[comp.id] = r["row"]
        _compare(db, ch, comp, r)
        _flag_unclear_bending(ch, r)
    info["matched_ids"] = set(matched)
    # ---- components missing from the revised file
    if order and opts["detect_missing"]:
        subs_in_file = {r["sub"] for r in rows}
        for c in existing:
            if c.id in matched or c.lifecycle == "cancelled":
                continue
            if opts["missing_scope"] == "suborders_in_file" and c.suborder.suborder_number not in subs_in_file:
                continue
            if any(x["component_id"] == c.id for x in changes):
                continue
            changes.append(dict(row_no=None, category="missing", component_id=c.id, part_number=c.part_number, name=c.name, data={},
                                diffs={}, warnings=["This component is missing from the uploaded revision. Please review before cancellation."],
                                errors=[], needs_decision=False, options=["keep", "review", "cancel", "move"], resolution="keep",
                                base=base_hash(c), state=manufacturing_state(db, c)))
    return info, changes


def _flag_unclear_bending(ch: dict, r: dict) -> None:
    """A bending cell that is not clearly yes or no is never interpreted silently: the row waits for the user's choice."""
    b = r.get("bending") or {}
    if b.get("status") != "ambiguous" or ch["category"] in ("error", "duplicate"):
        return
    ch["warnings"].append(f"Bending value '{b.get('raw', '')}' is not clear (use Yes/No). Choose Required or Not required for this part.")
    ch["needs_decision"] = True
    if ch["category"] == "unchanged":
        ch["category"] = "updated"
    if not ch.get("options"):
        ch["options"] = ["apply", "skip"]


def _compare(db: Session, ch: dict, comp: Component, r: dict) -> None:
    ch["component_id"] = comp.id
    ch["base"] = base_hash(comp)
    ch["diffs"] = diff_row(db, comp, r)
    st = manufacturing_state(db, comp)
    ch["state"] = st
    if comp.lifecycle == "cancelled":
        ch.update(category="ambiguous", needs_decision=True, options=["skip", "reactivate"])
        ch["warnings"].append("This component was cancelled earlier. Reactivate it, or leave it cancelled?")
        return
    if not ch["diffs"]:
        ch["category"] = "unchanged"
        return
    ch["category"] = "updated"
    qty_below = False
    if "quantity" in ch["diffs"]:
        floor = comps_svc.min_allowed_qty(comp)
        if ch["diffs"]["quantity"]["new"] < floor:
            qty_below = True
            ch["warnings"].append(f"Excel quantity {ch['diffs']['quantity']['new']} is below the {floor} already completed/written off. "
                                  "Production is never reset: set the quantity to the completed amount, or skip this row.")
    spec_started = False
    if any(k in ch["diffs"] for k in SPEC_FIELDS):
        if st["started"] or st["material_issued"]:
            spec_started = True
            why = []
            if st["started"]:
                why.append(f"manufacturing has started ({', '.join(st['started'])})")
            if st["material_issued"]:
                why.append("material has already been issued")
            ch["warnings"].append("Specification change but " + " and ".join(why) + ". Affected processes: " +
                                  (", ".join(s.process.name for s in comp.steps if s.is_enabled) or "none") +
                                  ". Explicit approval is required; the old specification is kept in the revision history.")
        elif st["reserved"]:
            ch["warnings"].append("Existing material reservations for this component will be released - re-check stock afterwards.")
    if "suborder" in ch["diffs"]:
        ch["warnings"].append(f"Component moves from sub-order {ch['diffs']['suborder']['old']} to {ch['diffs']['suborder']['new']}.")
    rb = (ch.get("data") or {}).get("bending_required")
    if rb is False and bending_started(comp):
        ch["warnings"].append("Excel says bending is not required, but bending has already started on this part. "
                              "The bending requirement is left unchanged.")
    # "apply" = take every change; "set_to_completed" = take every change but clamp the quantity to what is already produced
    ch["options"] = ["set_to_completed", "skip"] if qty_below else ["apply", "skip"]
    ch["needs_decision"] = qty_below or spec_started


def summarise(info: dict, changes: list[dict]) -> dict:
    cnt = lambda cat: sum(1 for c in changes if c["category"] == cat)
    kinds = lambda k: sum(1 for c in changes if k in c.get("diffs", {}))
    errors = sum(1 for c in changes if c["category"] == "error") + len(info["errors"])
    return {"order_number": info["order_number"], "order_exists": info["order_exists"], "new": cnt("new"), "updated": cnt("updated"),
            "unchanged": cnt("unchanged"), "missing": cnt("missing"), "duplicates": cnt("duplicate"), "ambiguous": cnt("ambiguous"),
            "errors": errors, "quantity_changes": kinds("quantity"), "material_changes": kinds("material"), "grade_changes": kinds("grade"),
            "thickness_changes": kinds("thickness"), "sheet_size_changes": kinds("sheet_size"), "drawing_changes": kinds("drawing"),
            "pending_decisions": sum(1 for c in changes if c.get("needs_decision")),
            "can_apply": errors == 0 and cnt("duplicate") == 0 and not _needs_bending_choice(info, changes), "file_errors": info["errors"], "rows": len(changes),
            "bending_changes": kinds("bending"), "bending": _bending_summary(info, changes)}


def _needs_bending_choice(info: dict, changes: list[dict]) -> bool:
    det = info.get("bending") or {}
    return bool(not det.get("mapped") and not det.get("default") and any(c["category"] == "new" for c in changes))


def _bending_summary(info: dict, changes: list[dict]) -> dict:
    live = [c for c in changes if c["category"] not in ("error", "duplicate", "missing") and (c.get("data") or {}).get("bending")]
    st = lambda k: sum(1 for c in live if c["data"]["bending"]["status"] == k)
    det = info.get("bending") or {}
    no_col = not det.get("mapped")
    new_parts = sum(1 for c in changes if c["category"] == "new")
    return {"column": det.get("mapped"), "needs_choice": bool(det.get("needs_choice")),
            "no_column": no_col, "default": det.get("default"),
            # v3.1: a sheet without a bending column must not be guessed: the user picks all / none / manual before importing
            "needs_default_choice": bool(no_col and new_parts and not det.get("default")),
            "default_options": ["all", "none", "manual"] if no_col else [],
            "total_parts": len(live) if live else new_parts,
            "candidates": [{"header": c["header"], "sample": c["sample"], "score": c["score"]} for c in det.get("candidates", [])],
            "rejected": det.get("rejected", []), "required": st("required"), "not_required": st("not_required"),
            "ambiguous": st("ambiguous")}


# ------------------------------------------------------------------------------------------ sessions
def create_preview(db: Session, user: User, filename: str, data: bytes, mapping: dict | None, options: dict | None,
                   default_company_id: int | None = None, order_number: str = "", default_suborder: str = "") -> ExcelImportSession:
    headers, body, meta, header_row = read_table(filename, data)
    if not body:
        raise HTTPException(422, "The file has a header but no data rows")
    bend = detect_bending(headers, body)
    mp = {k: (v or None) for k, v in (mapping or suggest_mapping(headers, body)).items()}
    if "bending" not in mp:                      # a mapping sent without a bending entry: still look for the column
        mp["bending"] = bend["column"]
    order_default = (order_number or meta_order_number(meta)).strip()
    bdef = (options or {}).get("bending_default")
    if bdef not in (None, "all", "none", "manual"):
        raise HTTPException(422, "bending_default must be all, none or manual")
    rows = parse_rows(db, headers, body, mp, {"order": order_default, "sub": default_suborder.strip(),
                                              "bending_default": bdef if not mp.get("bending") else None})
    opts = OPTIONS_DEFAULT | (options or {}) | {"sheet_info": meta, "header_row": header_row,
                                               "order_from": "column" if mp.get("order_number") else "form" if order_number else "sheet header" if order_default else ""}
    info, changes = analyse(db, rows, opts, default_company_id)
    info["bending"] = {**bend, "mapped": mp.get("bending"), "default": bdef}
    summary = summarise(info, changes)
    sha = hashlib.sha256(data).hexdigest()
    sess = ExcelImportSession(filename=filename, sha256=sha, status="previewed", order_number=info["order_number"], mapping=mp,
                              options=opts | {"default_company_id": default_company_id},
                              rows=[{k: v for k, v in r.items() if k != "errors"} for r in rows], summary=summary, uploaded_by=user.id)
    order = db.scalar(select(Order).where(Order.order_number == info["order_number"])) if info["order_number"] else None
    sess.order_id = order.id if order else None
    db.add(sess)
    db.flush()
    d = Path(get_settings().storage_dir) / "excel_imports"
    d.mkdir(parents=True, exist_ok=True)
    ext = Path(filename).suffix.lower() or ".xlsx"
    p = d / f"{sess.id}_{sha[:12]}{ext}"
    p.write_bytes(data)
    sess.stored_path = str(p)
    for c in changes:
        keep = {k: c[k] for k in ("row_no", "category", "component_id", "part_number", "name", "data", "diffs", "warnings", "errors",
                                  "needs_decision", "options") if k in c}
        if not keep.get("options") and c["category"] in ("new", "updated"):
            keep["options"] = ["apply", "skip"]
        res = c.get("resolution") or ("pending" if c.get("needs_decision") else "none" if c["category"] in ("unchanged", "error", "duplicate")
                                      else "apply")
        data_blob = dict(keep["data"]) | ({"_base": c["base"]} if c.get("base") else {}) | ({"_state": c["state"]} if c.get("state") else {})
        keep["data"] = data_blob
        db.add(ExcelImportChange(session_id=sess.id, resolution=res, **keep))
    audit(db, user, "excel.preview", "excel_session", sess.id, {"file": filename, "order": info["order_number"], **{k: v for k, v in summary.items() if isinstance(v, int)}})
    db.flush()
    return sess


def change_out(c: ExcelImportChange) -> dict:
    data = {k: v for k, v in (c.data or {}).items() if not k.startswith("_")}
    return {"id": c.id, "row": c.row_no, "category": c.category, "component_id": c.component_id, "part_number": c.part_number,
            "name": c.name, "diffs": c.diffs, "warnings": c.warnings, "errors": c.errors, "needs_decision": c.needs_decision,
            "options": c.options, "resolution": c.resolution, "resolution_reason": c.resolution_reason,
            "target_suborder_id": c.target_suborder_id, "link_component_id": c.link_component_id, "data": data,
            "manufacturing": (c.data or {}).get("_state"), "bending": bending_view(c)}


def bending_view(c: ExcelImportChange) -> dict | None:
    """What the preview shows per row: the cell as typed, how it was read, and the resulting route."""
    d = c.data or {}
    b, ov = d.get("bending"), d.get("_bending_override")
    if not b and not ov:
        return None
    status = {"required": "required", "not_required": "not_required"}.get(ov) or (b or {}).get("status", "not_required")
    return {"excel_value": (b or {}).get("raw", ""), "status": status, "corrected": bool(ov),
            "workflow": "Needs your decision" if status == "ambiguous" else workflow_label(status == "required"),
            "change": (c.diffs or {}).get("bending")}


def session_out(s: ExcelImportSession, changes: list[ExcelImportChange] | None = None) -> dict:
    out = {"id": s.id, "filename": s.filename, "status": s.status, "order_number": s.order_number, "order_id": s.order_id,
           "revision_no": s.revision_no, "summary": s.summary, "uploaded_by": s.uploaded_by, "created_at": s.created_at,
           "decided_by": s.decided_by, "decided_at": s.decided_at, "decision_note": s.decision_note, "sha256": s.sha256,
           "mapping": s.mapping, "options": s.options}
    if changes is not None:
        out["changes"] = [change_out(c) for c in changes]
    return out


# ------------------------------------------------------------------------------------------ apply / reject
def _lock_session(db: Session, sid: int) -> ExcelImportSession:
    s = db.scalar(select(ExcelImportSession).where(ExcelImportSession.id == sid).with_for_update())
    if not s:
        raise HTTPException(404, "Import session not found")
    return s


def _next_revision(db: Session, comp_id: int) -> int:
    return (db.scalar(select(func.max(ComponentRevision.revision_no)).where(ComponentRevision.component_id == comp_id)) or 0) + 1


def _record(db: Session, comp: Component, user: User, before: dict, changes: dict, sid: int | None, source: str, note: str = ""):
    db.add(ComponentRevision(component_id=comp.id, revision_no=_next_revision(db, comp.id), source=source, session_id=sid,
                             changed_by=user.id, snapshot=before, changes=changes, note=note))


def _get_or_make_sub(db: Session, order: Order, number: str) -> Suborder:
    so = db.scalar(select(Suborder).where(Suborder.suborder_number == number))
    if so:
        if so.order_id != order.id:
            raise HTTPException(409, f"Sub-order {number} belongs to another order")
        return so
    so = Suborder(order_id=order.id, suborder_number=number, priority=order.priority)
    db.add(so)
    db.flush()
    return so


def release_if_reserved(db: Session, comp: Component, user: User, why: str) -> bool:
    if db.scalar(select(func.count()).select_from(MaterialReservation).where(
            MaterialReservation.component_id == comp.id, MaterialReservation.status == "active")):
        inv.release_component_reservations(db, comp.id, user, why)
        return True
    return False


def apply_row_update(db: Session, comp: Component, r: dict, user: User, sid: int | None, resolution: str = "apply",
                     source: str = "excel", note: str = "") -> dict:
    """Apply the non-blank values of an Excel-style row to an existing component (also used by the bulk editor)."""
    diffs = diff_row(db, comp, r)
    if not diffs:
        return {}
    before = snapshot(comp)
    d: dict = {}
    applied = dict(diffs)
    if "quantity" in diffs:
        new, floor = diffs["quantity"]["new"], comps_svc.min_allowed_qty(comp)
        if new < floor:
            if resolution != "set_to_completed":
                raise HTTPException(409, f"{comp.name}: quantity {new} is below the {floor} already produced; an explicit decision is required")
            new = floor
            applied["quantity"] = {"old": diffs["quantity"]["old"], "new": new, "clamped_from": diffs["quantity"]["new"]}
        if new != comp.required_qty:
            d["required_qty"] = new
        else:
            applied.pop("quantity")
    if "material" in diffs or "grade" in diffs:
        d["material_id"] = r["material_id"]
    if "thickness" in diffs:
        d["thickness_mm"] = D(r["thickness"])
    if "sheet_size" in diffs:
        d["sheet_length_mm"], d["sheet_width_mm"] = D(r["sheet_len"]), D(r["sheet_wid"])
    if "drawing" in diffs:
        d["drawing_number"] = r.get("drawing_number", comp.drawing_number)
        d["drawing_revision"] = r.get("drawing_revision", comp.drawing_revision)
        d["pdf_name"] = r.get("pdf_name", comp.pdf_name)
    for k, attr in (("name", "name"), ("description", "description"), ("part_number", "part_number")):
        if k in diffs:
            d[attr] = r["name"] if k == "name" else r[k]
    if any(k in diffs for k in SPEC_FIELDS) and release_if_reserved(db, comp, user, "Specification changed by Excel revision"):
        applied["reservations_released"] = True
    if "suborder" in diffs:
        comp.suborder_id = _get_or_make_sub(db, comp.suborder.order, r["sub"]).id
        db.flush()
        db.refresh(comp)
    if d:
        comps_svc.apply_component_changes(db, comp, d)
    if "bending" in diffs:
        wf.set_bending(db, comp, bool(r["bending_required"]), user, source="excel" if source == "excel" else "manual")
    try:
        db.flush()
    except Exception as e:  # unique part number inside a sub-order etc.
        raise HTTPException(409, f"{comp.name}: {str(e.__cause__ or e)[:160]}")
    _record(db, comp, user, before, applied, sid, source, note)
    audit(db, user, "component.excel_update" if source == "excel" else "component.bulk_edit", "component", comp.id,
          {k: v for k, v in applied.items() if isinstance(v, dict)})
    return applied


def _create_component(db: Session, order: Order, r: dict, user: User, template_id: int | None = None) -> Component:
    so = _get_or_make_sub(db, order, r["sub"])
    c = Component(suborder_id=so.id, name=r["name"], part_number=r["part_number"], description=r.get("description", ""),
                  drawing_number=r.get("drawing_number", ""), drawing_revision=r.get("drawing_revision", ""),
                  pdf_name=r.get("pdf_name", ""), material_id=r.get("material_id"), thickness_mm=D(r["thickness"]) if r.get("thickness") else None,
                  sheet_length_mm=D(r["sheet_len"]) if r.get("sheet_len") else None,
                  sheet_width_mm=D(r["sheet_wid"]) if r.get("sheet_wid") else None,
                  required_qty=r["qty"], delivery_date=order.expected_delivery, priority=so.priority)
    db.add(c)
    try:
        db.flush()
    except Exception as e:
        raise HTTPException(409, f"Cannot add {r['name']}: {str(e.__cause__ or e)[:160]}")
    wf.build_default_workflow(db, c, user, None, template_id)
    if "bending_required" in r:
        if r["bending_required"] != c.bending_required:
            wf.set_bending(db, c, r["bending_required"], user, source="excel")
        else:
            c.bending_source = "excel"
    audit(db, user, "component.excel_create", "component", c.id, {"name": c.name, "part_number": c.part_number,
                                                                  "bending_required": c.bending_required})
    return c


def _cancel_component(db: Session, comp: Component, user: User, reason: str, sid: int | None) -> None:
    before = snapshot(comp)
    for s in comp.steps:
        if s.status != "completed" and s.completed_qty == 0 and s.rejected_qty == 0:
            s.status, s.is_enabled, s.cancel_reason = "cancelled", False, reason
    release_if_reserved(db, comp, user, f"Component cancelled: {reason}")
    comp.lifecycle, comp.lifecycle_reason = "cancelled", reason
    _record(db, comp, user, before, {"lifecycle": {"old": before["lifecycle"], "new": "cancelled"}, "reason": reason}, sid, "excel", reason)
    audit(db, user, "component.cancel", "component", comp.id, {"reason": reason, "via": "excel"})


def _row_for_apply(data: dict) -> dict:
    """The stored Excel row, with the user's bending correction (if any) applied on top."""
    r = dict(data)
    ov = r.pop("_bending_override", None)
    if ov:
        r["bending_required"] = ov == "required"
        r["bending"] = {**(r.get("bending") or {"raw": ""}), "status": ov, "blank": False, "corrected": True}
    return r


def set_decisions(db: Session, sess: ExcelImportSession, changes: list[ExcelImportChange], decisions: list[dict]) -> None:
    by_id = {c.id: c for c in changes}
    for d in decisions:
        c = by_id.get(d.get("change_id"))
        if not c:
            raise HTTPException(422, f"Unknown change id {d.get('change_id')}")
        bnd = d.get("bending") or None
        if bnd not in (None, "required", "not_required"):
            raise HTTPException(422, f"Row {c.row_no or c.name}: bending must be 'required' or 'not_required'")
        res = d.get("resolution")
        if not res and bnd:      # only the bending was corrected: keep the row's own resolution (an undecided row is applied)
            res = "apply" if c.resolution == "pending" and "apply" in (c.options or []) else c.resolution
        if bnd:
            c.data = {**(c.data or {}), "_bending_override": bnd}
        if res not in (c.options or []) and not (bnd and res == c.resolution):
            raise HTTPException(422, f"Row {c.row_no or c.name}: '{res}' is not allowed (choose one of {', '.join(c.options or []) or 'none'})")
        if res == "cancel" and len((d.get("reason") or "").strip()) < 3:
            raise HTTPException(422, f"{c.name}: a reason is required to cancel a component")
        if res == "move":
            tgt = db.get(Suborder, d.get("target_suborder_id") or 0)
            comp = db.get(Component, c.component_id)
            if not tgt or not comp or tgt.order_id != comp.suborder.order_id:
                raise HTTPException(422, f"{c.name}: choose a sub-order of the same order to move it to")
            c.target_suborder_id = tgt.id
        c.resolution, c.resolution_reason = res, (d.get("reason") or "").strip()
        if res.startswith("link:"):
            c.link_component_id = int(res.split(":")[1])
    db.flush()


def apply_session(db: Session, user: User, sid: int, decisions: list[dict], note: str = "") -> ExcelImportSession:
    sess = _lock_session(db, sid)
    if sess.status != "previewed":
        raise HTTPException(409, f"This import is already {sess.status}")
    if not sess.summary.get("can_apply"):
        raise HTTPException(422, "This file has errors or duplicate rows; fix the Excel file and upload it again")
    changes = list(db.scalars(select(ExcelImportChange).where(ExcelImportChange.session_id == sid).order_by(ExcelImportChange.id)))
    set_decisions(db, sess, changes, decisions)
    unclear = [c for c in changes if c.resolution not in ("skip", "none", "keep") and (c.data or {}).get("bending", {}).get("status") == "ambiguous"
               and not (c.data or {}).get("_bending_override")]
    if unclear:
        raise HTTPException(422, "Bending is unclear for: " + "; ".join(
            f"row {c.row_no} {c.name} ('{c.data['bending'].get('raw', '')}')" for c in unclear) + " - choose Required or Not required")
    pend = [c for c in changes if c.resolution == "pending"]
    if pend:
        raise HTTPException(422, "Decisions are required for: " + "; ".join(f"row {c.row_no or '-'} {c.name} ({', '.join(c.options)})" for c in pend))
    order = db.get(Order, sess.order_id) if sess.order_id else db.scalar(select(Order).where(Order.order_number == sess.order_number))
    # stale-preview guard: components must still look exactly like they did at preview time
    for c in changes:
        base = (c.data or {}).get("_base")
        comp_id = c.link_component_id or c.component_id
        if base and comp_id and c.resolution not in ("skip", "none", "keep"):
            comp = db.scalar(select(Component).where(Component.id == comp_id).with_for_update(of=Component))
            if comp is None or (not c.link_component_id and base_hash(comp) != base):
                raise HTTPException(409, f"'{c.name}' changed after the preview was made. Upload the file again to get a fresh comparison.")
    if order is None:
        co_name = next((c.data.get("company") for c in changes if c.data.get("company")), None)
        company = None
        if co_name:
            company = db.scalar(select(Company).where(func.lower(Company.name) == co_name.lower()))
            if not company:
                company = Company(name=co_name)
                db.add(company)
                db.flush()
        elif sess.options.get("default_company_id"):
            company = db.get(Company, sess.options["default_company_id"])
        if not company:
            raise HTTPException(422, "Choose a company to create the new order")
        if not company.is_active:
            raise HTTPException(409, f"Company '{company.name}' is archived. Restore it before importing.")
        order = Order(order_number=sess.order_number, company_id=company.id)
        db.add(order)
        db.flush()
        audit(db, user, "order.create", "order", order.id, {"via": "excel", "order_number": order.order_number})
    sess.order_id = order.id
    done = {"new": 0, "updated": 0, "skipped": 0, "kept": 0, "reviewed": 0, "cancelled": 0, "moved": 0, "reactivated": 0, "unchanged": 0}
    for c in changes:
        r, res = _row_for_apply(c.data or {}), c.resolution
        if c.category == "unchanged":
            done["unchanged"] += 1
        elif res == "skip":
            done["skipped"] += 1
        elif c.category == "new" or res == "new":
            _create_component(db, order, r, user, sess.options.get("template_id"))
            done["new"] += 1
        elif c.category == "missing":
            comp = db.get(Component, c.component_id)
            if res == "keep":
                done["kept"] += 1
            elif res == "review":
                before = snapshot(comp)
                comp.lifecycle, comp.lifecycle_reason = "review", "Missing from Excel revision - under review"
                _record(db, comp, user, before, {"lifecycle": {"old": before["lifecycle"], "new": "review"}}, sess.id, "excel")
                audit(db, user, "component.review", "component", comp.id, {"via": "excel"})
                done["reviewed"] += 1
            elif res == "cancel":
                _cancel_component(db, comp, user, c.resolution_reason, sess.id)
                done["cancelled"] += 1
            elif res == "move":
                before = snapshot(comp)
                tgt = db.get(Suborder, c.target_suborder_id)
                comp.suborder_id = tgt.id
                try:
                    db.flush()
                except Exception as e:
                    raise HTTPException(409, f"Cannot move {comp.name}: {str(e.__cause__ or e)[:160]}")
                _record(db, comp, user, before, {"suborder": {"old": before["suborder"], "new": tgt.suborder_number}}, sess.id, "excel")
                audit(db, user, "component.move", "component", comp.id, {"to": tgt.suborder_number})
                done["moved"] += 1
        else:  # updated / linked / reactivate
            comp = db.get(Component, c.link_component_id or c.component_id)
            if res == "reactivate":
                before = snapshot(comp)
                comp.lifecycle, comp.lifecycle_reason = "active", ""
                _record(db, comp, user, before, {"lifecycle": {"old": "cancelled", "new": "active"}}, sess.id, "excel")
                done["reactivated"] += 1
            applied = apply_row_update(db, comp, r, user, sess.id, res if res == "set_to_completed" else "apply")
            if applied or res == "reactivate":
                done["updated"] += 1 if applied else 0
            else:
                done["unchanged"] += 1
    recompute_order_status(db, order)
    _auto_link_drawings(db, user, order)
    sess.status, sess.decided_by, sess.decided_at, sess.decision_note = "applied", user.id, datetime.now(timezone.utc), note
    sess.revision_no = (db.scalar(select(func.max(ExcelImportSession.revision_no)).where(
        ExcelImportSession.order_id == order.id, ExcelImportSession.status == "applied")) or 0) + 1
    sess.summary = dict(sess.summary) | {"applied": done}
    audit(db, user, "excel.apply", "excel_session", sess.id, {"order": order.order_number, "revision": sess.revision_no, **done})
    db.flush()
    return sess


def _auto_link_drawings(db: Session, user: User, order: Order) -> None:
    """V4.2: parts whose PDF name now exactly matches a file in the order's drawing folder get that drawing. Never blocks an import."""
    try:
        with db.begin_nested():
            from app.services.order_drawings import auto_link_order
            auto_link_order(db, user, order)
    except Exception:      # noqa: BLE001
        import logging
        logging.getLogger("tantra.excel").exception("drawing auto-link after import failed")


def reject_session(db: Session, user: User, sid: int, note: str) -> ExcelImportSession:
    sess = _lock_session(db, sid)
    if sess.status != "previewed":
        raise HTTPException(409, f"This import is already {sess.status}")
    sess.status, sess.decided_by, sess.decided_at, sess.decision_note = "rejected", user.id, datetime.now(timezone.utc), note
    audit(db, user, "excel.reject", "excel_session", sess.id, {"note": note})
    db.flush()
    return sess


# ------------------------------------------------------------------------------------------ revision comparison
def compare_sessions(a: ExcelImportSession, b: ExcelImportSession) -> dict:
    """Row-level diff between two uploaded files (matched by sub-order + part number, else sub-order + name)."""
    key = lambda r: (norm(r.get("sub")), norm(r.get("part_number")) or "nm:" + norm(r.get("name")))
    A, B = {key(r): r for r in a.rows}, {key(r): r for r in b.rows}
    fields = ("name", "qty", "material_id", "thickness", "sheet_len", "sheet_wid", "drawing_number", "drawing_revision", "pdf_name", "description")
    added = [B[k] for k in B if k not in A]
    removed = [A[k] for k in A if k not in B]
    changed = []
    for k in A.keys() & B.keys():
        diff = {f: {"from": A[k].get(f), "to": B[k].get(f)} for f in fields if A[k].get(f) != B[k].get(f)}
        if diff:
            changed.append({"sub": A[k].get("sub"), "part_number": B[k].get("part_number"), "name": B[k].get("name"), "changes": diff})
    return {"from": {"id": a.id, "revision": a.revision_no, "filename": a.filename}, "to": {"id": b.id, "revision": b.revision_no, "filename": b.filename},
            "added": added, "removed": removed, "changed": changed,
            "unchanged": len(A.keys() & B.keys()) - len(changed)}


# ------------------------------------------------------------------------------------------ in-app bulk editor
BULK_FIELDS = ("quantity", "material_id", "thickness_mm", "sheet_size_id", "sheet_length_mm", "sheet_width_mm",
               "drawing_number", "drawing_revision", "pdf_name", "description")


def _bulk_row(db: Session, comp: Component, ch: dict) -> dict:
    """Turn the editor's changes into the same row shape the Excel engine uses, validated for THIS component."""
    r: dict = {"name": "", "part_number": "", "sub": ""}
    if ch.get("quantity") is not None:
        q = ch["quantity"]
        if int(q) != q or q <= 0:
            raise HTTPException(422, "Quantity must be a positive whole number")
        r["qty"] = int(q)
    mat = comp.material
    if ch.get("material_id") is not None:
        mat = db.get(Material, ch["material_id"])
        if not mat or not mat.is_active:
            raise HTTPException(422, "Unknown or inactive material")
        r["material_id"] = mat.id
    if ch.get("thickness_mm") is not None:
        t = D(str(ch["thickness_mm"]))
        if mat:
            t = sh.check_thickness(mat, t)
        elif t <= 0:
            raise HTTPException(422, "Thickness must be positive")
        r["thickness"] = str(t.quantize(D("0.01")))
    elif ch.get("material_id") is not None and comp.thickness_mm is not None and mat:
        try:
            sh.check_thickness(mat, comp.thickness_mm)
        except HTTPException as e:
            raise HTTPException(422, f"{comp.name}: existing thickness no longer fits the new material - set the thickness too ({e.detail})")
    if ch.get("sheet_size_id") is not None or ch.get("sheet_length_mm") is not None or ch.get("sheet_width_mm") is not None:
        l, w, _s = sh.resolve_size(db, ch.get("sheet_size_id"), ch.get("sheet_length_mm"), ch.get("sheet_width_mm"))
        r["sheet_len"], r["sheet_wid"] = str(l), str(w)
    for k in ("drawing_number", "drawing_revision", "description"):
        if ch.get(k) is not None:
            r[k] = str(ch[k]).strip()
    if ch.get("pdf_name") is not None:
        from app.services.order_drawings import clean_pdf_name
        r["pdf_name"] = clean_pdf_name(ch["pdf_name"])
    if len(r) == 3:
        raise HTTPException(422, "Nothing to change: give at least one field")
    return r


def bulk_load(db: Session, ids: list[int], lock: bool = False) -> list[Component]:
    if not ids:
        raise HTTPException(422, "Select at least one component")
    if len(set(ids)) != len(ids) or len(ids) > 2000:
        raise HTTPException(422, "Component ids must be unique (max 2000 per edit)")
    q = select(Component).where(Component.id.in_(ids)).order_by(Component.id)
    if lock:
        q = q.with_for_update(of=Component)
    comps = list(db.scalars(q).unique())
    if len(comps) != len(ids):
        raise HTTPException(404, f"Unknown component id(s): {sorted(set(ids) - {c.id for c in comps})}")
    return comps


def bulk_preview(db: Session, ids: list[int], ch: dict) -> dict:
    out = []
    for comp in bulk_load(db, ids):
        item = {"component_id": comp.id, "name": comp.name, "part_number": comp.part_number,
                "order_number": comp.suborder.order.order_number, "suborder_number": comp.suborder.suborder_number,
                "warnings": [], "needs_decision": False, "options": []}
        if comp.lifecycle == "cancelled":
            item.update(diffs={}, status="cancelled", warnings=["Cancelled component - cannot be edited"])
            out.append(item)
            continue
        r = _bulk_row(db, comp, ch)
        tmp = {"diffs": {}, "warnings": [], "options": [], "needs_decision": False}
        _compare(db, tmp, comp, r)
        item.update(diffs=tmp["diffs"], warnings=tmp["warnings"], needs_decision=tmp["needs_decision"], manufacturing=tmp.get("state"),
                    options=tmp["options"] if tmp["diffs"] else [], status="changed" if tmp["diffs"] else "unchanged")
        out.append(item)
    return {"affected": sum(1 for i in out if i["status"] == "changed"), "unchanged": sum(1 for i in out if i["status"] == "unchanged"),
            "cancelled": sum(1 for i in out if i["status"] == "cancelled"),
            "pending_decisions": sum(1 for i in out if i["needs_decision"]), "items": out}


def bulk_apply(db: Session, user: User, ids: list[int], ch: dict, decisions: dict[int, str], note: str = "") -> dict:
    comps = bulk_load(db, ids, lock=True)
    plan = []
    for comp in comps:
        if comp.lifecycle == "cancelled":
            raise HTTPException(409, f"{comp.name} is cancelled and cannot be edited")
        r = _bulk_row(db, comp, ch)
        tmp = {"diffs": {}, "warnings": [], "options": [], "needs_decision": False}
        _compare(db, tmp, comp, r)
        if not tmp["diffs"]:
            continue
        dec = decisions.get(comp.id)
        if tmp["needs_decision"]:
            if dec not in tmp["options"]:
                raise HTTPException(422, f"{comp.name}: a decision is required ({', '.join(tmp['options'])}). " + " ".join(tmp["warnings"]))
        else:
            dec = dec or "apply"
            if dec not in ("apply", "skip"):
                raise HTTPException(422, f"{comp.name}: '{dec}' is not a valid choice here")
        plan.append((comp, r, dec))
    done = {"changed": 0, "skipped": 0}
    for comp, r, dec in plan:
        if dec == "skip":
            done["skipped"] += 1
            continue
        if apply_row_update(db, comp, r, user, None, dec, source="bulk_edit", note=note):
            done["changed"] += 1
    for oid in {c.suborder.order_id for c, _, _ in plan}:
        recompute_order_status(db, db.get(Order, oid))
        _auto_link_drawings(db, user, db.get(Order, oid))
    audit(db, user, "component.bulk_edit_batch", "component", "", {"components": len(ids), **done})
    db.flush()
    return {"components": len(ids), "unchanged": len(ids) - len(plan), **done}
