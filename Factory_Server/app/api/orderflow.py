"""v3.1 order-level API: board, overview, whole-order / multi-part stage updates, history, workspace, QR labels, inspections, order-based XP config."""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import current_user, has, require
from app.core.permissions import NON_FLOOR_ROLES
from app.core.db import get_db
from app.models import Component, Order, OrderXpAward, Suborder, User
from app.services import inspection as insp
from app.services import labels as lbl
from app.services import order_board as board_svc
from app.services import order_claims, order_ops, order_xp
from app.services.order_ops import update_mode

router = APIRouter(tags=["orderflow"])
D = Depends(get_db, scope="function")


def _order(db: Session, oid: int) -> Order:
    o = db.get(Order, oid)
    if not o:
        raise HTTPException(404, "Order not found")
    return o


# ---- dashboard / overview / history -------------------------------------------------------------------------------
@router.get("/orders/board")
def order_board(status: str = Query("active", pattern="^(active|completed|all)$"), q: str = "", limit: int = 100, offset: int = 0,
                db: Session = D, _=Depends(require("orders.read"))):
    st = {"active": ("open", "in_progress"), "completed": ("completed",), "all": ("open", "in_progress", "completed")}[status]
    return board_svc.board(db, st, q, limit, offset)


@router.get("/workspace/orders")
def my_workspace(db: Session = D, user: User = Depends(require("orders.read"))):
    return board_svc.workspace(db, user)


@router.get("/orders/upcoming")
def upcoming_orders(db: Session = D, user: User = Depends(require("tasks.claim"))):
    """v4.3: upcoming whole orders (previous stage not finished yet) that I may reserve for my own stage(s)."""
    return order_claims.upcoming(db, user)


class ClaimIn(BaseModel):
    process_id: int | None = None


@router.post("/orders/{oid}/claim")
def claim_order(oid: int, body: ClaimIn | None = None, db: Session = D, user: User = Depends(require("tasks.claim"))):
    return order_claims.claim(db, user, oid, body.process_id if body else None)


@router.get("/orders/{oid}/claims")
def order_claim_list(oid: int, db: Session = D, _=Depends(require("orders.read"))):
    _order(db, oid)
    return order_claims.for_order(db, oid)


@router.delete("/order-claims/{claim_id}")
def release_claim(claim_id: int, db: Session = D, user: User = Depends(current_user)):
    return order_claims.release(db, user, claim_id)


@router.get("/orders/{oid}/overview")
def order_overview(oid: int, process_id: int | None = None, q: str = Query("", max_length=100), limit: int | None = Query(None, ge=1, le=1000),
                   db: Session = D, _=Depends(require("orders.read"))):
    """Order details. `?q=` searches the parts of THIS order only (drawing no., part name, item no., description, PDF name)."""
    return board_svc.overview(db, _order(db, oid), process_id, q, limit)


@router.get("/orders/{oid}/timeline")
def order_timeline(oid: int, db: Session = D, _=Depends(require("orders.read"))):
    return board_svc.timeline(db, _order(db, oid))


# ---- whole-order / multi-part updates -----------------------------------------------------------------------------
class StageUpdateIn(BaseModel):
    action: str
    part_ids: list[int] | None = None
    note: str = Field(default="", max_length=1000)
    machine_id: int | None = None
    client_op_id: str | None = Field(default=None, max_length=60)
    atomic: bool = False
    dry_run: bool = False


@router.post("/orders/{oid}/stages/{process_id}/update")
def stage_update(oid: int, process_id: int, body: StageUpdateIn, db: Session = D, user: User = Depends(current_user)):
    return order_ops.stage_update(db, user, oid, process_id, body.action, part_ids=body.part_ids, note=body.note,
                                  machine_id=body.machine_id, client_op_id=body.client_op_id, atomic=body.atomic, dry_run=body.dry_run)


# ---- QR labels -----------------------------------------------------------------------------------------------------
class LabelIn(BaseModel):
    duplicate_policy: str = "ask"


def _label_perm(user: User = Depends(current_user)) -> User:
    if not (has(user, "labels.print") or has(user, "orders.write")):
        raise HTTPException(403, "You may not generate labels")
    return user


@router.post("/orders/{oid}/labels")
def ensure_labels(oid: int, body: LabelIn | None = None, db: Session = D, user: User = Depends(_label_perm)):
    o = _order(db, oid)
    res = lbl.ensure_labels(db, o, user, (body.duplicate_policy if body else "ask"))
    by = {c.id: c for c in res["components"]}
    return {"order_number": o.order_number, "labels": len(res["printable"]), "created": res["created"], "reused": res["reused"],
            "items": [{"component_id": l.component_id, "drawing": by[l.component_id].drawing_number, "part": by[l.component_id].name,
                       "quantity": by[l.component_id].required_qty, "shared_with": l.alias_of_id, "print_count": l.print_count}
                      for l in res["labels"]]}


@router.post("/orders/{oid}/labels/pdf")
def labels_pdf(oid: int, body: LabelIn | None = None, db: Session = D, user: User = Depends(_label_perm)):
    """GENERATE CUTOUT LABELS: one A4-packed PDF, one label per part. Safe to call again: the same QR identities are re-printed."""
    o = _order(db, oid)
    pdf, meta = lbl.build_pdf(db, o, user, body.duplicate_policy if body else "ask")
    name = f"labels_{o.order_number}.pdf".replace("/", "-").replace(" ", "_")
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Label-Count": str(meta["labels"]),
                             "X-Labels-Per-Page": str(meta["labels_per_page"]), "X-Pages": str(meta["pages"]),
                             "X-Labels-Created": str(meta["created"])})


# ---- inspections ----------------------------------------------------------------------------------------------------
class InspectIn(BaseModel):
    result: str
    remarks: str = Field(default="", max_length=2000)
    rework_instructions: str = Field(default="", max_length=2000)
    quantity_checked: int | None = None


@router.post("/components/{cid}/inspections", status_code=201)
def record_inspection(cid: int, body: InspectIn, db: Session = D, user: User = Depends(current_user)):
    c = db.get(Component, cid)
    if not c:
        raise HTTPException(404, "Part not found")
    i = insp.record(db, user, c, body.result, body.remarks, body.rework_instructions, body.quantity_checked)
    return {"id": i.id, "status": insp.current_status(db, c)}


@router.get("/components/{cid}/inspections")
def inspection_history(cid: int, db: Session = D, _=Depends(require("orders.read"))):
    c = db.get(Component, cid)
    if not c:
        raise HTTPException(404, "Part not found")
    return {"status": insp.current_status(db, c), "history": insp.history(db, c)}


@router.post("/labels/{token}/inspections", status_code=201)
def inspect_by_label(token: str, body: InspectIn, db: Session = D, user: User = Depends(current_user)):
    l = lbl.find_label(db, token.upper())
    if not l:
        raise HTTPException(404, "Unknown label")
    prim = db.get(type(l), l.alias_of_id) if l.alias_of_id else l
    return record_inspection(prim.component_id, body, db, user)


# ---- order-based XP -------------------------------------------------------------------------------------------------
@router.get("/xp/order-config")
def get_order_xp(db: Session = D, _=Depends(require("xp.configure"))):
    return {"config": order_xp.get_config(db), "defaults": order_xp.DEFAULT}


@router.put("/xp/order-config")
def put_order_xp(body: dict, db: Session = D, _=Depends(require("xp.configure"))):
    try:
        return {"config": order_xp.set_config(db, body)}
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get("/xp/pending")
def xp_pending(db: Session = D, user: User = Depends(current_user)):
    """v4.1: my carried-over XP and an estimate of what I will get on stages I have worked on that are not finished yet."""
    if user.is_non_floor:
        return {"enabled": False}
    return {"enabled": True, **order_xp.pending_for_user(db, user)}


@router.get("/orders/{oid}/xp")
def order_xp_awards(oid: int, db: Session = D, _=Depends(require("orders.read"))):
    _order(db, oid)
    rows = db.scalars(select(OrderXpAward).where(OrderXpAward.order_id == oid).order_by(OrderXpAward.id)).all()
    names = {u.id: u.full_name for u in db.scalars(select(User))}
    return [{"process_id": r.process_id, "user_id": r.user_id, "employee": names.get(r.user_id), "share_pct": r.share_pct,
             "pieces": r.pieces, "parts": r.parts, "xp": r.xp, "details": r.details, "at": r.created_at} for r in rows]
