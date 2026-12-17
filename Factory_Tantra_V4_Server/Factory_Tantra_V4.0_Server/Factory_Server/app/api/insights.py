"""Order tree / dashboard, QR + scan, drawing viewer pages, rework list and the owner's System Health."""
import io
from datetime import date, datetime, timezone
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from app.api.deps import current_user, require
from app.api.orders import comp_out, step_out
from app.core.config import get_settings
from app.core.db import get_db
from app.models import (Attachment, Component, ComponentProcess, Order, ProductionLog, Suborder, User, UserSession)

router = APIRouter(tags=["insights"])
from app.core.version import APP_VERSION as SERVER_VERSION
BACKUP_EXT = (".zip", ".gz", ".tgz", ".tar", ".sql", ".dump", ".bak")   # placeholders such as .gitkeep are not backups


def comp_status(c: Component, today: date | None = None) -> str:
    """cancelled / completed / in_progress / pending - plus `delayed` computed separately."""
    if c.lifecycle == "cancelled":
        return "cancelled"
    eff = max(c.required_qty - c.written_off_qty, 0)
    if c.completed_qty >= eff:
        return "completed"
    started = any(s.is_enabled and (s.completed_qty > 0 or s.started_at or s.status in ("in_progress", "partially_completed")) for s in c.steps)
    return "in_progress" if started else "pending"


def is_delayed(c: Component, status: str, today: date) -> bool:
    return status in ("pending", "in_progress") and c.delivery_date is not None and c.delivery_date < today


def _pct(done, req):
    return round(100 * done / req, 1) if req else 0.0


def _proc_out(s: ComponentProcess, names: dict) -> dict:
    o = step_out(s)
    o["assigned_to"] = names.get(s.assigned_user_id)
    o["cancel_reason"] = s.cancel_reason
    return o


@router.get("/orders/{oid}/tree")
def order_tree(oid: int, q: str = "", status: str = "", product_id: int | None = None, expand: str = "",
               include_processes: bool = False, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    """ORDER -> PRODUCTS (sub-orders) -> SUB-PRODUCTS (components) -> PROCESSES. Collapsed by default: processes are only
    returned for components listed in `expand` (comma separated ids) or when include_processes=true. Completed
    processes are grouped separately so the active ones stay on top. Search matches name, part number and drawing number;
    status is pending / in_progress / completed / delayed / cancelled."""
    o = db.get(Order, oid)
    if not o:
        raise HTTPException(404, "Order not found")
    if status and status not in ("pending", "in_progress", "completed", "delayed", "cancelled"):
        raise HTTPException(422, "status must be pending, in_progress, completed, delayed or cancelled")
    today = date.today()
    expand_ids = {int(x) for x in expand.split(",") if x.strip().isdigit()}
    names = {u.id: u.full_name for u in db.scalars(select(User))}
    needle = q.strip().lower()
    products, tot = [], {"required": 0, "completed": 0}
    for sub in db.scalars(select(Suborder).where(Suborder.order_id == oid).order_by(Suborder.id)):
        if product_id and sub.id != product_id:
            continue
        comps, preq, pdone = [], 0, 0
        for c in sorted(sub.components, key=lambda c: c.id):
            st = comp_status(c, today)
            eff = max(c.required_qty - c.written_off_qty, 0)
            if c.lifecycle != "cancelled":
                preq += eff
                pdone += min(c.completed_qty, eff)
            delayed = is_delayed(c, st, today)
            if status and not (st == status or (status == "delayed" and delayed)):
                continue
            if needle and needle not in f"{c.name} {c.part_number} {c.drawing_number}".lower():
                continue
            row = comp_out(c) | {"status": st, "delayed": delayed}
            if include_processes or c.id in expand_ids:
                steps = sorted(c.steps, key=lambda s: s.sequence)
                row["processes"] = [_proc_out(s, names) for s in steps if s.status != "completed"]
                row["completed_processes"] = [_proc_out(s, names) for s in steps if s.status == "completed"]
                row["completed_processes_count"] = len(row["completed_processes"])
            else:
                row["processes_total"] = len(c.steps)
                row["processes_completed"] = sum(1 for s in c.steps if s.status == "completed")
            comps.append(row)
        tot["required"] += preq
        tot["completed"] += pdone
        if (status or needle) and not comps:
            continue
        products.append({"id": sub.id, "product_number": sub.suborder_number, "description": sub.description, "components": comps,
                         "component_count": len(comps), "required": preq, "completed": pdone, "progress_pct": _pct(pdone, preq)})
    return {"order_id": o.id, "order_number": o.order_number, "status": o.status, "progress_pct": _pct(tot["completed"], tot["required"]),
            "required": tot["required"], "completed": tot["completed"], "products": products}


@router.get("/orders/{oid}/dashboard")
def order_dashboard(oid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    o = db.get(Order, oid)
    if not o:
        raise HTTPException(404, "Order not found")
    today = date.today()
    comps = list(db.scalars(select(Component).join(Suborder).where(Suborder.order_id == oid)).unique())
    live = [c for c in comps if c.lifecycle != "cancelled"]
    stats = {"completed": 0, "in_progress": 0, "pending": 0, "delayed": 0}
    req = done = 0
    for c in live:
        st = comp_status(c, today)
        stats[st] += 1
        stats["delayed"] += is_delayed(c, st, today)
        eff = max(c.required_qty - c.written_off_qty, 0)
        req += eff
        done += min(c.completed_qty, eff)
    from app.services.inventory import check_and_reserve
    need = [c for c in live if c.material_id and c.thickness_mm and c.completed_qty < c.required_qty]
    short = []
    if need:
        for r in check_and_reserve(db, need, None, dry_run=True)["results"]:
            if r["status"] in ("shortage", "no_stock_item"):
                c = next(x for x in need if x.id == r["component_id"])
                short.append({"component_id": c.id, "component": c.name, "material": c.material.name, "status": r["status"],
                              "shortfall_sheets": r.get("shortfall")})
    return {"order_id": oid, "order_number": o.order_number, "status": o.status, "total_products": len(o.suborders),
            "total_components": len(live), "cancelled_components": len(comps) - len(live), **stats,
            "required_pieces": req, "completed_pieces": done, "progress_pct": _pct(done, req), "material_shortages": short,
            "deadline": o.expected_delivery}


# ------------------------------------------------------------------------------------------ QR + scan
def qr_code(cid: int) -> str:
    return f"TANTRA:C:{cid}"


@router.get("/components/{cid}/qr.png")
def component_qr(cid: int, scale: int = Query(8, ge=2, le=20), db: Session = Depends(get_db, scope="function"),
                 _=Depends(require("orders.read"))):
    """PNG QR for the component sticker/drawing. The code is the immutable internal Component ID, so a label printed
    once stays valid through every Excel revision."""
    import segno
    if not db.get(Component, cid):
        raise HTTPException(404, "Component not found")
    buf = io.BytesIO()
    segno.make(qr_code(cid), error="m").save(buf, kind="png", scale=scale, border=2)
    return Response(buf.getvalue(), media_type="image/png")


def scan_info(db: Session, c: Component, detailed: bool = False) -> dict:
    names = {u.id: u.full_name for u in db.scalars(select(User))}
    steps = sorted(c.steps, key=lambda s: s.sequence)
    st = comp_status(c)
    drawings = [{"id": a.id, "filename": a.filename, "content_type": a.content_type, "size_bytes": a.size_bytes}
                for a in db.scalars(select(Attachment).where(Attachment.owner_type == "component", Attachment.owner_id == c.id).order_by(Attachment.id.desc()))]
    o = c.suborder.order
    out = {"component": comp_out(c) | {"status": st, "delayed": is_delayed(c, st, date.today())}, "qr": qr_code(c.id),
           "order": {"id": c.suborder.order_id, "order_number": o.order_number, "company": o.company.name,
                     "delivery_date": c.delivery_date or c.suborder.delivery_date or o.expected_delivery},
           "product": {"id": c.suborder.id, "number": c.suborder.suborder_number},
           "drawing": {"number": c.drawing_number, "revision": c.drawing_revision, "files": drawings},
           "processes": [_proc_out(s, names) for s in steps if s.status != "cancelled"]}
    if detailed:
        from app.services import inspection as insp
        from app.models import WorkflowHistory
        from app.services import order_board
        out["part"] = {"name": c.name, "quantity": c.required_qty, "material": c.material.name if c.material else None,
                       "thickness_mm": c.thickness_mm}
        out["inspection"] = {"status": insp.current_status(db, c), "history": insp.history(db, c)}
        out["history"] = [e for e in order_board.timeline(db, o) if e["kind"] in ("stage_started", "stage_update", "stage_completed", "handover", "inspection", "issue")][-50:]
        out["workflow_history"] = [{"action": h.action, "at": h.created_at, "detail": h.detail} for h in
                                   db.scalars(select(WorkflowHistory).where(WorkflowHistory.component_id == c.id).order_by(WorkflowHistory.id.desc()).limit(30))]
    return out


@router.get("/scan")
def scan(code: str, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    """Resolve a scanned QR text (TANTRA:C:<id>) to the component with order, drawing, quantity, material, thickness,
    processes and current status."""
    from app.services import labels as lbl
    tok = lbl.parse_code(code)
    if tok:                                   # v3.1 secure label: unguessable token, no database id inside the QR
        l = lbl.find_label(db, tok)
        prim = db.get(type(l), l.alias_of_id) if l and l.alias_of_id else l
        c = db.get(Component, prim.component_id) if prim else None
        if not c:
            raise HTTPException(404, "Unknown or withdrawn label")
        info = scan_info(db, c, detailed=True)
        info["label"] = {"shared": l.alias_of_id is not None}
        return info
    parts = code.strip().split(":")
    if len(parts) != 3 or parts[0] != "TANTRA" or parts[1] != "C" or not parts[2].isdigit():
        raise HTTPException(422, "Not a Factory Tantra component or label code")
    c = db.get(Component, int(parts[2]))
    if not c:
        raise HTTPException(404, "Component not found (it may have been deleted)")
    return scan_info(db, c, detailed=True)


@router.get("/components/{cid}/scan")
def component_scan(cid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    c = db.get(Component, cid)
    if not c:
        raise HTTPException(404, "Component not found")
    return scan_info(db, c)


# ------------------------------------------------------------------------------------------ drawing viewer
def _pdf_path(db: Session, aid: int) -> tuple[Attachment, Path]:
    a = db.get(Attachment, aid)
    p = Path(get_settings().storage_dir) / "attachments" / a.stored_name if a else None
    if not a or not p.exists():
        raise HTTPException(404, "Drawing file not found")
    if not (a.filename.lower().endswith(".pdf") or a.content_type == "application/pdf"):
        raise HTTPException(415, "Preview is available for PDF drawings. DWG/DXF files must be converted to PDF "
                                 "(download the file and open it in a CAD viewer)")
    return a, p


@router.get("/drawings/{aid}/info")
def drawing_info(aid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    import fitz
    a, p = _pdf_path(db, aid)
    try:
        doc = fitz.open(p)
    except Exception:
        raise HTTPException(422, "This PDF cannot be read")
    with doc:
        return {"attachment_id": a.id, "filename": a.filename, "pages": doc.page_count,
                "page_sizes": [[round(pg.rect.width), round(pg.rect.height)] for pg in doc][:200]}


@router.get("/drawings/{aid}/page/{n}.png")
def drawing_page(aid: int, n: int, scale: float = Query(1.5, ge=0.2, le=4.0), rotate: int = Query(0), thumb: bool = False,
                 db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    """One page as PNG (1-based). `rotate` 0/90/180/270, `scale` zoom (thumbnails: thumb=true). The app pinches/zooms the image."""
    import fitz
    if rotate not in (0, 90, 180, 270):
        raise HTTPException(422, "rotate must be 0, 90, 180 or 270")
    a, p = _pdf_path(db, aid)
    with fitz.open(p) as doc:
        if not 1 <= n <= doc.page_count:
            raise HTTPException(404, f"Page {n} does not exist (1-{doc.page_count})")
        pix = doc[n - 1].get_pixmap(matrix=fitz.Matrix(0.25 if thumb else scale, 0.25 if thumb else scale).prerotate(rotate), alpha=False)
        return Response(pix.tobytes("png"), media_type="image/png")


# ------------------------------------------------------------------------------------------ rework
@router.get("/rework")
def rework_list(open_only: bool = True, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    """Rejected / rework quantities per task with the last reason and the employee responsible (from the production log)."""
    rows = []
    q = select(ComponentProcess).where(ComponentProcess.is_enabled.is_(True), (ComponentProcess.rejected_qty > 0) | (ComponentProcess.rework_qty > 0))
    for s in db.scalars(q).unique():
        if open_only and s.rework_qty <= 0:
            continue
        last = db.scalar(select(ProductionLog).where(ProductionLog.component_process_id == s.id,
                                                    (ProductionLog.rejected_delta > 0) | (ProductionLog.rework_delta > 0))
                         .order_by(ProductionLog.id.desc()))
        u = db.get(User, last.user_id) if last else None
        rows.append({"task_id": s.id, "order_number": s.component.suborder.order.order_number, "component_id": s.component_id,
                     "component": s.component.name, "stage": s.process.name, "rejected_qty": s.rejected_qty, "rework_qty": s.rework_qty,
                     "rework_status": "open" if s.rework_qty > 0 else "closed", "reason": last.note if last else "",
                     "rejection_mode": last.rejection_mode if last else "", "responsible": u.full_name if u else None,
                     "last_at": last.created_at if last else None})
    return sorted(rows, key=lambda r: (r["rework_status"] != "open", -(r["rework_qty"] + r["rejected_qty"])))


# ------------------------------------------------------------------------------------------ system health (owner)
def _migrations(db: Session) -> dict:
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    current = db.execute(text("select version_num from alembic_version")).scalar()
    try:
        head = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
    except Exception:
        head = None
    return {"current": current, "head": head, "up_to_date": head is not None and current == head}


@router.get("/system/health")
def system_health(db: Session = Depends(get_db, scope="function"), _=Depends(require("system.configure"))):
    t0 = datetime.now(timezone.utc)
    db_ok, err = True, ""
    try:
        db.execute(text("select 1"))
    except Exception as e:  # pragma: no cover
        db_ok, err = False, str(e)[:120]
    ms = round((datetime.now(timezone.utc) - t0).total_seconds() * 1000, 1)
    sessions = list(db.execute(select(UserSession, User).join(User, User.id == UserSession.user_id)
                               .where(UserSession.revoked_at.is_(None)).order_by(UserSession.id.desc()).limit(50)))
    bdir = Path(get_settings().storage_dir) / "backups"
    backups = sorted((f for f in bdir.glob("*") if f.is_file() and not f.name.startswith(".") and f.suffix.lower() in BACKUP_EXT), key=lambda f: f.stat().st_mtime, reverse=True) if bdir.exists() else []
    last = backups[0] if backups else None
    day = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    mig = _migrations(db)
    return {"server": {"status": "ok" if db_ok and mig["up_to_date"] else "degraded", "version": SERVER_VERSION, "time": t0},
            "database": {"connected": db_ok, "error": err, "response_ms": ms},
            "migrations": mig,
            "api": {"response_ms": ms, "status": "ok"},
            "devices": {"active_sessions": len(sessions),
                        "sessions": [{"user": u.full_name, "device": s.device_name, "since": s.created_at} for s, u in sessions[:20]]},
            "backup": {"last_backup": datetime.fromtimestamp(last.stat().st_mtime, timezone.utc) if last else None,
                       "file": last.name if last else None, "size_bytes": last.stat().st_size if last else None, "count": len(backups),
                       "warning": None if last and (t0.timestamp() - last.stat().st_mtime) < 36 * 3600 else "No backup in the last 36 hours"},
            "sync": {"offline_entries_applied_today": db.scalar(select(func.count()).select_from(ProductionLog).where(
                ProductionLog.client_op_id.is_not(None), ProductionLog.created_at >= day)) or 0,
                "note": "Pending/failed offline entries are queued on each phone; the Sync screen of the app shows them"},
            "app": {"minimum_app_version": "2.1.0"}}
