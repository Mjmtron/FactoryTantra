"""Excel synchronisation API: inspect -> preview -> (decisions) -> approve/reject, plus revision history and bulk editor."""
import json
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.api.deps import require
from app.core.db import get_db
from app.models import ComponentRevision, ExcelImportChange, ExcelImportSession, Order, User
from app.services import excel_sync as X

router = APIRouter(prefix="/excel", tags=["excel-sync"])
PERM = ("orders.import", "orders.write")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


async def _read(file: UploadFile) -> bytes:
    data = await file.read(X.MAX_BYTES + 1)
    if len(data) > X.MAX_BYTES:
        raise HTTPException(413, "Import file larger than 10 MB")
    return data


@router.get("/template")
def template(_=Depends(require("orders.import"))):
    return Response(X.template_xlsx(), media_type=XLSX, headers={"Content-Disposition": 'attachment; filename="factory_tantra_order_template.xlsx"'})


@router.post("/inspect")
async def inspect(file: UploadFile = File(...), _=Depends(require("orders.import"))):
    """Read the header row and suggest the column mapping, so customers with different Excel layouts can still import."""
    headers, body, meta, header_row = X.read_table(file.filename or "", await _read(file))
    sug = X.suggest_mapping(headers, body)
    bend = X.detect_bending(headers, body)
    order = X.meta_order_number(meta)
    # fields a sheet may legitimately lack: order/sub-order (taken from the sheet header or the upload form)
    lacking = [f for f in X.REQUIRED if not sug.get(f) and not (f in ("order_number", "suborder_number") and order)]
    return {"headers": headers, "header_row": header_row, "rows": len(body), "sheet_info": meta, "suggested_order_number": order,
            "suggested_mapping": sug, "fields": X.FIELD_LABELS, "required": X.REQUIRED, "unmapped_required": lacking,
            "identity": "part_number" if sug.get("part_number") else "drawing_number" if sug.get("drawing_number") else "none",
            "sample": [r for _, r in body[:3]],
            # v3.1: the column that says whether a part needs bending; when several columns qualify the app lets the user pick
            "bending": {"column": bend["column"], "needs_choice": bend["needs_choice"], "rejected": bend["rejected"],
                        "candidates": [{"header": c["header"], "sample": c["sample"], "filled": c["filled"]} for c in bend["candidates"]]}}


@router.post("/preview", status_code=201)
async def preview(file: UploadFile = File(...), mapping: str = Form(""), options: str = Form(""), company_id: int | None = Form(None),
                  order_number: str = Form(""), order_id: int | None = Form(None), default_suborder: str = Form(""),
                  template_id: int | None = Form(None),
                  db: Session = Depends(get_db, scope="function"), user: User = Depends(require(*PERM))):
    """Compare the file with the database WITHOUT changing any order. Returns every detected change for review."""
    try:
        mp = json.loads(mapping) if mapping else None
        op = json.loads(options) if options else None
    except json.JSONDecodeError:
        raise HTTPException(422, "mapping/options must be JSON")
    if order_id:  # revising an existing order: pick it instead of retyping its number
        o = db.get(Order, order_id)
        if not o:
            raise HTTPException(404, "Order not found")
        if order_number and order_number.strip() != o.order_number:
            raise HTTPException(422, f"order_id belongs to order {o.order_number}, not {order_number}")
        order_number = o.order_number
    if template_id:
        op = (op or {}) | {"template_id": template_id}
    sess = X.create_preview(db, user, file.filename or "upload.xlsx", await _read(file), mp, op, company_id, order_number, default_suborder)
    changes = list(db.scalars(select(ExcelImportChange).where(ExcelImportChange.session_id == sess.id).order_by(ExcelImportChange.id)))
    return X.session_out(sess, changes)


@router.get("/sessions/{sid}")
def get_session(sid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.import"))):
    s = db.get(ExcelImportSession, sid)
    if not s:
        raise HTTPException(404, "Import session not found")
    return X.session_out(s, list(db.scalars(select(ExcelImportChange).where(ExcelImportChange.session_id == sid).order_by(ExcelImportChange.id))))


class Decision(BaseModel):
    change_id: int
    resolution: str = ""                 # may be left empty when the decision only corrects the bending status
    reason: str = ""
    target_suborder_id: int | None = None
    bending: str | None = None           # "required" | "not_required": the user's correction of the bending status of this row


class ApproveIn(BaseModel):
    decisions: list[Decision] = []
    note: str = Field(default="", max_length=500)


@router.post("/sessions/{sid}/approve")
def approve(sid: int, body: ApproveIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require(*PERM))):
    """Apply the previewed changes in ONE transaction (all or nothing). Rows needing a decision must have one."""
    s = X.apply_session(db, user, sid, [d.model_dump() for d in body.decisions], body.note)
    return X.session_out(s, list(db.scalars(select(ExcelImportChange).where(ExcelImportChange.session_id == sid).order_by(ExcelImportChange.id))))


class RejectIn(BaseModel):
    note: str = Field(default="", max_length=500)


@router.post("/sessions/{sid}/reject")
def reject(sid: int, body: RejectIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require(*PERM))):
    return X.session_out(X.reject_session(db, user, sid, body.note))


@router.get("/sessions/{sid}/file")
def download_original(sid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.import"))):
    s = db.get(ExcelImportSession, sid)
    if not s or not s.stored_path or not Path(s.stored_path).exists():
        raise HTTPException(404, "Original file not found")
    return FileResponse(s.stored_path, filename=s.filename)


@router.get("/sessions")
def list_sessions(order_id: int | None = None, order_number: str | None = None, status: str | None = None, limit: int = 100,
                  db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.import"))):
    """Excel revision history (newest first), with who uploaded, when, and what was detected/applied/rejected."""
    q = select(ExcelImportSession).order_by(ExcelImportSession.id.desc())
    if order_id:
        q = q.where(ExcelImportSession.order_id == order_id)
    if order_number:
        q = q.where(ExcelImportSession.order_number == order_number)
    if status:
        q = q.where(ExcelImportSession.status == status)
    out = []
    for s in db.scalars(q.limit(min(limit, 500))):
        o = X.session_out(s)
        n = db.scalar(select(func.count()).select_from(ExcelImportChange).where(
            ExcelImportChange.session_id == s.id, ExcelImportChange.resolution == "skip"))
        o["rows_rejected"] = n
        out.append(o)
    return out


@router.get("/compare")
def compare(a: int, b: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.import"))):
    sa_, sb = db.get(ExcelImportSession, a), db.get(ExcelImportSession, b)
    if not sa_ or not sb:
        raise HTTPException(404, "Import session not found")
    if sa_.order_number != sb.order_number:
        raise HTTPException(422, "Only revisions of the same order can be compared")
    return X.compare_sessions(sa_, sb)


@router.get("/components/{cid}/revisions")
def component_revisions(cid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    """Old specifications of one component (before each Excel / bulk change)."""
    rows = db.scalars(select(ComponentRevision).where(ComponentRevision.component_id == cid).order_by(ComponentRevision.revision_no.desc()))
    return [{"revision_no": r.revision_no, "source": r.source, "session_id": r.session_id, "changed_by": r.changed_by,
             "before": r.snapshot, "changes": r.changes, "note": r.note, "at": r.created_at} for r in rows]


# ------------------------------------------------------------------------------------------ in-app bulk editor
bulk = APIRouter(prefix="/bulk-edit", tags=["bulk-edit"])


class BulkChanges(BaseModel):
    quantity: int | None = Field(default=None, gt=0)
    material_id: int | None = None
    thickness_mm: float | None = Field(default=None, gt=0)
    sheet_size_id: int | None = None
    sheet_length_mm: float | None = Field(default=None, gt=0)
    sheet_width_mm: float | None = Field(default=None, gt=0)
    drawing_number: str | None = Field(default=None, max_length=100)
    drawing_revision: str | None = Field(default=None, max_length=30)
    pdf_name: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=1000)


class BulkIn(BaseModel):
    component_ids: list[int]
    changes: BulkChanges
    decisions: dict[int, str] = {}
    note: str = Field(default="", max_length=300)


@bulk.post("/preview")
def bulk_preview(body: BulkIn, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.write"))):
    """Show exactly which components a shared edit would change (and what needs a decision) - writes nothing."""
    return X.bulk_preview(db, body.component_ids, body.changes.model_dump(exclude_none=True))


@bulk.post("/apply")
def bulk_apply(body: BulkIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require("orders.write"))):
    """All-or-nothing. Every rule of the Excel sync applies (completed production is never reset, specification changes
    after manufacturing started need an explicit decision, old specifications go to the revision history)."""
    return X.bulk_apply(db, user, body.component_ids, body.changes.model_dump(exclude_none=True), body.decisions, body.note)
