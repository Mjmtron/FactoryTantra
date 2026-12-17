"""Companies > Orders > Suborders > Components (+ per-component workflow editing, duplication, reservation)."""
from datetime import timedelta
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload
from app.api.deps import require
from app.core.db import get_db
from app.models import (Company, Component, ComponentProcess, Material, Order, Suborder, User, WorkflowHistory)
from app.schemas.orders import (BendingIn, RequirementIn, AddStepIn, ComponentIn, ComponentPatch, CompanyIn, CompanyPatch, DuplicateIn, EnableIn,
                                OrderIn, OrderPatch, OverrideIn, ReorderIn, ReserveIn, SuborderIn, SuborderPatch)
from app.services import inventory as inv
from app.services import workflow as wf
from app.services.audit import audit
from app.services.events import emit
from app.services.notify import notify_permission, notify_users
from app.services.components import apply_component_changes, notify_delivery_changed
from app.services.production import recompute_component, recompute_order_status

router = APIRouter(tags=["orders"])


# ----------------------------------------------------------------------------- serializers
def step_out(s: ComponentProcess) -> dict:
    dep = wf.dependency_state(s) if s.is_enabled else {"ok": False, "reason": "disabled"}
    return {"id": s.id, "process_id": s.process_id, "process": s.process.name, "sequence": s.sequence,
            "is_enabled": s.is_enabled, "required_qty": s.required_qty, "effective_required": s.effective_required,
            "completed_qty": s.completed_qty, "rejected_qty": s.rejected_qty, "rework_qty": s.rework_qty,
            "written_off_qty": s.written_off_qty, "pending_qty": s.pending_qty, "status": s.status,
            "assigned_user_id": s.assigned_user_id, "machine_id": s.machine_id, "started_at": s.started_at,
            "completed_at": s.completed_at, "notes": s.notes, "can_start": dep["ok"],
            "blocked_reason": "" if dep["ok"] else dep["reason"], "dependency_overridden": bool(s.dependency_override_by),
            "requirement": s.requirement, "skip_reason": s.skip_reason}


def comp_out(c: Component, steps: bool = False) -> dict:
    eff = max(c.required_qty - c.written_off_qty, 0)
    out = {"id": c.id, "suborder_id": c.suborder_id, "name": c.name, "drawing_number": c.drawing_number, "pdf_name": c.pdf_name,
           "material_id": c.material_id, "material": c.material.name if c.material else None,
           "thickness_mm": c.thickness_mm, "length_mm": c.length_mm, "width_mm": c.width_mm,
           "required_qty": c.required_qty, "completed_qty": c.completed_qty, "rejected_qty": c.rejected_qty,
           "rework_qty": c.rework_qty, "written_off_qty": c.written_off_qty, "pending_qty": max(eff - c.completed_qty, 0),
           "progress_pct": round(100 * min(c.completed_qty, eff) / eff, 1) if eff else 100.0,
           "delivery_date": c.delivery_date, "priority": c.priority, "part_number": c.part_number,
           "drawing_revision": c.drawing_revision, "description": c.description, "lifecycle": c.lifecycle,
           "sheet_length_mm": c.sheet_length_mm, "sheet_width_mm": c.sheet_width_mm,
           "bending_required": c.bending_required, "bending_source": c.bending_source,
           "bending_label": "BENDING REQUIRED" if c.bending_required else "BENDING NOT REQUIRED"}
    if steps:
        out["steps"] = [step_out(s) for s in sorted(c.steps, key=lambda s: s.sequence)]
        out.update(part_state(c))
    return out


def part_state(c: Component) -> dict:
    """The part's own route and where it stands: workflow = names of its enabled steps in order; current_stage = the first one
    that is not completed (None when the whole route is done); status_label = a one-line summary for lists."""
    route = wf.enabled_steps(c)
    cur = next((s for s in route if s.status != "completed"), None)
    if cur is None:
        label = "Completed" if route else "No workflow"
    elif cur.status in ("not_started", "assigned") and cur is route[0] and not any(s.completed_qty for s in route):
        label = "Not started"
    else:
        label = f"{cur.process.name}: {cur.status.replace('_', ' ')}"
    return {"workflow": [s.process.name for s in route], "current_stage": cur.process.name if cur else None,
            "status_label": label}


def order_comps(db: Session, order_id: int, with_steps: bool = False) -> list[Component]:
    q = select(Component).join(Suborder).where(Suborder.order_id == order_id).order_by(Suborder.id, Component.id)
    if with_steps:
        q = q.options(selectinload(Component.steps))
    return db.scalars(q).unique().all()


def progress(comps: list[Component]) -> dict:
    req = sum(max(c.required_qty - c.written_off_qty, 0) for c in comps)
    done = sum(min(c.completed_qty, max(c.required_qty - c.written_off_qty, 0)) for c in comps)
    return {"components": len(comps), "required": req, "completed": done,
            "progress_pct": round(100 * done / req, 1) if req else 0.0,
            "components_completed": sum(1 for c in comps if c.completed_qty >= c.required_qty - c.written_off_qty)}


def order_out(db: Session, o: Order, detail: bool = False) -> dict:
    comps = order_comps(db, o.id, with_steps=detail)
    out = {"id": o.id, "order_number": o.order_number, "company_id": o.company_id, "company": o.company.name,
           "received_date": o.received_date, "expected_delivery": o.expected_delivery, "archived": o.archived_at is not None, "priority": o.priority,
           "category": o.category, "description": o.description, "status": o.status, **progress(comps)}
    if detail:
        # v3.1: the ORDER is the unit of work; parts are its components. One consolidated progress, one list of parts,
        # each part carrying its own bending decision and route.
        live = [c for c in comps if c.lifecycle != "cancelled"]
        out["parts_total"] = len(live)
        out["bending_parts"] = sum(1 for c in live if c.bending_required)
        out["parts"] = [{**comp_out(c, steps=True), "suborder_number": c.suborder.suborder_number} for c in comps]
        out["suborders"] = []
        for s in o.suborders:
            sc = [c for c in comps if c.suborder_id == s.id]
            out["suborders"].append({"id": s.id, "suborder_number": s.suborder_number, "delivery_date": s.delivery_date,
                                     "priority": s.priority, "description": s.description, **progress(sc)})
    return out


def _get(db, model, id_, label):
    row = db.get(model, id_)
    if not row:
        raise HTTPException(404, f"{label} not found")
    return row


# ----------------------------------------------------------------------------- companies
def _company_name(db: Session, name: str, cid: int | None = None) -> str:
    name = " ".join(name.split())
    if not name:
        raise HTTPException(422, "Company name is required")
    q = select(Company.id).where(func.lower(Company.name) == name.lower())
    if cid:
        q = q.where(Company.id != cid)
    if db.scalar(q):
        raise HTTPException(409, "Company already exists (check archived companies too)")
    return name


@router.get("/companies")
def list_companies(db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    return [{"id": c.id, "name": c.name, "contact_person": c.contact_person, "contact_details": c.contact_details,
             "address": c.address, "notes": c.notes, "is_active": c.is_active}
            for c in db.scalars(select(Company).order_by(Company.name))]


@router.post("/companies", status_code=201)
def create_company(body: CompanyIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("orders.write"))):
    body.name = _company_name(db, body.name)
    c = Company(**body.model_dump())
    db.add(c)
    db.flush()
    audit(db, u, "company.create", "company", c.id)
    return {"id": c.id, **body.model_dump(), "is_active": True}


@router.patch("/companies/{cid}")
def patch_company(cid: int, body: CompanyPatch, db: Session = Depends(get_db, scope="function"),
                  u: User = Depends(require("orders.write"))):
    c = _get(db, Company, cid, "Company")
    if body.name is not None:
        body.name = _company_name(db, body.name, cid)
    for k, v in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(c, k, v)
    audit(db, u, "company.update", "company", c.id)
    return {"id": c.id, "name": c.name, "contact_person": c.contact_person, "contact_details": c.contact_details,
            "address": c.address, "notes": c.notes, "is_active": c.is_active}


@router.delete("/companies/{cid}")
def delete_company(cid: int, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("orders.write"))):
    """A company with orders (including binned ones) is archived; an unused one is deleted."""
    c = _get(db, Company, cid, "Company")
    used = db.scalar(select(func.count()).select_from(Order).where(Order.company_id == cid))
    if used:
        c.is_active = False
    else:
        db.delete(c)
    audit(db, u, "company.archive" if used else "company.delete", "company", cid)
    return {"archived": bool(used), "deleted": not used}


# ----------------------------------------------------------------------------- orders
@router.get("/orders")
def list_orders(company_id: int | None = None, status: str | None = None, search: str | None = None, archived: str = "active",
                limit: int = 200, offset: int = 0, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    q = select(Order).order_by(Order.expected_delivery.nulls_last(), Order.id.desc())
    if company_id:
        q = q.where(Order.company_id == company_id)
    if status:
        q = q.where(Order.status == status)
    else:
        q = q.where(Order.status != "removed")      # removed (archived) orders only show with status=removed
    if archived == "active":                         # v3.0: archived (old completed) orders are hidden by default, never lost
        q = q.where(Order.archived_at.is_(None))
    elif archived == "only":
        q = q.where(Order.archived_at.is_not(None))
    if search:
        q = q.where(Order.order_number.ilike(f"%{search}%"))
    return [order_out(db, o) for o in db.scalars(q.limit(min(limit, 500)).offset(offset)).unique()]


@router.post("/orders", status_code=201)
def create_order(body: OrderIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("orders.write"))):
    if not _get(db, Company, body.company_id, "Company").is_active:
        raise HTTPException(409, "This company is archived")
    if db.scalar(select(Order).where(Order.order_number == body.order_number)):
        raise HTTPException(409, "Order number already exists")
    data = body.model_dump(exclude_none=True)
    folder_path = (data.pop("drawing_folder", "") or "").strip()
    o = Order(**data)
    db.add(o)
    db.flush()
    db.refresh(o)
    audit(db, u, "order.create", "order", o.id, {"order_number": o.order_number})
    folder_info = None
    if folder_path:          # V4.2: never blocks the order - a wrong folder is reported and can be fixed later
        from app.services import order_drawings as od
        try:
            with db.begin_nested():
                att = od.attach_folder(db, u, o, folder_path)
            folder_info = {"attached": True, "folder_id": att["folder_id"], "warnings": att["warnings"]}
        except ValueError as e:
            folder_info = {"attached": False, "error": str(e)}
    emit(db, "order.created", {"order_id": o.id}, permission="orders.read")
    out = order_out(db, o, detail=True)
    if folder_info is not None:
        out["drawing_folder"] = folder_info
    return out


@router.get("/orders/{oid}")
def get_order(oid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    return order_out(db, _get(db, Order, oid, "Order"), detail=True)


@router.patch("/orders/{oid}")
def patch_order(oid: int, body: OrderPatch, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("orders.write"))):
    o = _get(db, Order, oid, "Order")
    d = body.model_dump(exclude_unset=True)
    old_date, old_status = o.expected_delivery, o.status
    for k, v in d.items():
        setattr(o, k, v)
    audit(db, u, "order.update", "order", o.id, {k: str(v) for k, v in d.items()})
    if d.get("status") == "cancelled" and old_status != "cancelled":      # v4.1: pay the people for the work they already did
        from app.services import order_xp
        settled = order_xp.settle_cancelled(db, o, u)
        if settled:
            audit(db, u, "order.cancel_xp", "order", o.id, {"stages": settled})
    if "expected_delivery" in d and d["expected_delivery"] != old_date:
        notify_delivery_changed(db, o, old_date)
    emit(db, "order.updated", {"order_id": o.id}, permission="orders.read")
    return order_out(db, o, detail=True)


@router.delete("/orders/{oid}")
def remove_order_api(oid: int, reason: str = "", permanent: bool = False, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("orders.write"))):
    """Remove a completed, cancelled or wrongly entered order (see services/removal.py for exactly what happens)."""
    from app.services.removal import remove_order
    return remove_order(db, _get(db, Order, oid, "Order"), u, reason.strip(), permanent)


@router.post("/orders/{oid}/restore")
def restore_order_api(oid: int, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("orders.write"))):
    from app.services.removal import restore_order
    return order_out(db, restore_order(db, _get(db, Order, oid, "Order"), u))


@router.post("/orders/{oid}/suborders", status_code=201)
def create_suborder(oid: int, body: SuborderIn, db: Session = Depends(get_db, scope="function"),
                    u: User = Depends(require("orders.write"))):
    o = _get(db, Order, oid, "Order")
    if db.scalar(select(Suborder).where(Suborder.suborder_number == body.suborder_number)):
        raise HTTPException(409, "Suborder number already exists")
    s = Suborder(order_id=o.id, **body.model_dump())
    db.add(s)
    db.flush()
    audit(db, u, "suborder.create", "suborder", s.id)
    return {"id": s.id, "order_id": o.id, **body.model_dump()}


@router.patch("/suborders/{sid}")
def patch_suborder(sid: int, body: SuborderPatch, db: Session = Depends(get_db, scope="function"),
                   u: User = Depends(require("orders.write"))):
    s = _get(db, Suborder, sid, "Suborder")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(s, k, v)
    audit(db, u, "suborder.update", "suborder", s.id)
    emit(db, "order.updated", {"order_id": s.order_id}, permission="orders.read")
    return {"id": s.id, "suborder_number": s.suborder_number, "delivery_date": s.delivery_date, "priority": s.priority}


# ----------------------------------------------------------------------------- components
@router.get("/components")
def list_components(order_id: int | None = None, suborder_id: int | None = None, search: str | None = None,
                    limit: int = 500, offset: int = 0, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    q = select(Component).join(Suborder).order_by(Component.id)
    if order_id:
        q = q.where(Suborder.order_id == order_id)
    if suborder_id:
        q = q.where(Component.suborder_id == suborder_id)
    if search:
        q = q.where(Component.name.ilike(f"%{search}%") | Component.drawing_number.ilike(f"%{search}%"))
    return [comp_out(c) for c in db.scalars(q.limit(min(limit, 1000)).offset(offset)).unique()]


def _validate_component_refs(db, body):
    if body.material_id and not db.get(Material, body.material_id):
        raise HTTPException(422, "Material not found")


@router.post("/suborders/{sid}/components", status_code=201)
def create_component(sid: int, body: ComponentIn, db: Session = Depends(get_db, scope="function"),
                     u: User = Depends(require("orders.write"))):
    sub = _get(db, Suborder, sid, "Suborder")
    _validate_component_refs(db, body)
    d = body.model_dump(exclude={"process_ids", "template_id", "bending_required"})
    from app.services.order_drawings import auto_link_order, clean_pdf_name
    d["pdf_name"] = clean_pdf_name(d.get("pdf_name"))
    d["delivery_date"] = d["delivery_date"] or sub.delivery_date or sub.order.expected_delivery
    c = Component(suborder_id=sub.id, **d)
    db.add(c)
    db.flush()
    wf.build_default_workflow(db, c, u, body.process_ids, body.template_id)
    if body.bending_required is not None and body.bending_required != c.bending_required:
        wf.set_bending(db, c, body.bending_required, u, source="manual")
    elif body.bending_required is not None:
        c.bending_source = "manual"
    db.refresh(c)
    audit(db, u, "component.create", "component", c.id)
    if c.pdf_name or c.drawing_number:
        auto_link_order(db, u, sub.order)          # V4.2: exact name in the order's drawing folder -> linked
    emit(db, "order.updated", {"order_id": sub.order_id}, permission="orders.read")
    return comp_out(c, steps=True)


@router.get("/components/{cid}")
def get_component(cid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    return comp_out(_get(db, Component, cid, "Component"), steps=True)


@router.patch("/components/{cid}")
def patch_component(cid: int, body: ComponentPatch, db: Session = Depends(get_db, scope="function"),
                    u: User = Depends(require("orders.write"))):
    c = _get(db, Component, cid, "Component")
    d = body.model_dump(exclude_unset=True)
    if "material_id" in d and d["material_id"] and not db.get(Material, d["material_id"]):
        raise HTTPException(422, "Material not found")
    if d.get("pdf_name") is not None:
        from app.services.order_drawings import clean_pdf_name
        d["pdf_name"] = clean_pdf_name(d["pdf_name"])
    apply_component_changes(db, c, d)
    audit(db, u, "component.update", "component", c.id, {k: str(v) for k, v in d.items()})
    if "pdf_name" in d or "drawing_number" in d:
        from app.services.order_drawings import auto_link_order
        auto_link_order(db, u, c.suborder.order)
    emit(db, "order.updated", {"order_id": c.suborder.order_id}, permission="orders.read")
    return comp_out(c, steps=True)


@router.delete("/components/{cid}", status_code=204)
def delete_component(cid: int, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("orders.write"))):
    c = _get(db, Component, cid, "Component")
    if any(s.completed_qty or s.rejected_qty or s.started_at for s in c.steps):
        raise HTTPException(409, "Production already recorded; cannot delete this component")
    inv.release_component_reservations(db, c.id, u, "Component deleted")
    audit(db, u, "component.delete", "component", c.id, {"name": c.name})
    oid = c.suborder.order_id
    db.delete(c)
    emit(db, "order.updated", {"order_id": oid}, permission="orders.read")


# ----------------------------------------------------------------------------- per-component workflow
@router.post("/components/{cid}/workflow/steps", status_code=201)
def add_step(cid: int, body: AddStepIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("workflow.configure"))):
    c = _get(db, Component, cid, "Component")
    wf.add_step(db, c, body.process_id, u, body.after_step_id)
    emit(db, "workflow.changed", {"component_id": c.id}, permission="orders.read")
    db.refresh(c)
    return comp_out(c, steps=True)


@router.delete("/components/{cid}/workflow/steps/{step_id}")
def remove_step(cid: int, step_id: int, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("workflow.configure"))):
    c = _get(db, Component, cid, "Component")
    wf.remove_step(db, c, step_id, u)
    emit(db, "workflow.changed", {"component_id": c.id}, permission="orders.read")
    db.refresh(c)
    return comp_out(c, steps=True)


@router.put("/components/{cid}/workflow/order")
def reorder_steps(cid: int, body: ReorderIn, db: Session = Depends(get_db, scope="function"),
                  u: User = Depends(require("workflow.configure"))):
    c = _get(db, Component, cid, "Component")
    wf.reorder(db, c, body.ordered_step_ids, u)
    emit(db, "workflow.changed", {"component_id": c.id}, permission="orders.read")
    return comp_out(c, steps=True)


@router.put("/components/{cid}/workflow/steps/{step_id}/enabled")
def enable_step(cid: int, step_id: int, body: EnableIn, db: Session = Depends(get_db, scope="function"),
                u: User = Depends(require("workflow.configure"))):
    c = _get(db, Component, cid, "Component")
    wf.set_step_enabled(db, c, step_id, body.enabled, u)
    recompute_component(db, c)
    emit(db, "workflow.changed", {"component_id": c.id}, permission="orders.read")
    return comp_out(c, steps=True)


@router.put("/components/{cid}/workflow/steps/{step_id}/requirement")
def set_requirement(cid: int, step_id: int, body: RequirementIn, db: Session = Depends(get_db, scope="function"),
                    u: User = Depends(require("workflow.configure"))):
    c = _get(db, Component, cid, "Component")
    step = wf.set_requirement(db, c, step_id, body.requirement, body.reason, u)
    audit(db, u, "workflow.requirement", "component_process", step.id, {"requirement": body.requirement, "reason": body.reason})
    recompute_component(db, c)
    emit(db, "workflow.changed", {"component_id": c.id}, permission="orders.read")
    return comp_out(c, steps=True)


@router.put("/components/{cid}/bending")
def set_part_bending(cid: int, body: BendingIn, db: Session = Depends(get_db, scope="function"),
                     u: User = Depends(require("workflow.configure"))):
    """Switch bending on/off for ONE part. Other parts of the order are never touched; completed work and history are kept;
    a bending step that has already started cannot be switched off (409)."""
    c = _get(db, Component, cid, "Component")
    res = wf.set_bending(db, c, body.required, u, source="manual", reason=body.reason)
    audit(db, u, "component.bending", "component", c.id, {"required": body.required, "changed": res["changed"], "reason": body.reason})
    emit(db, "workflow.changed", {"component_id": c.id}, permission="orders.read")
    db.refresh(c)
    return {**comp_out(c, steps=True), "changed": res["changed"], "warnings": res["warnings"]}


@router.post("/components/{cid}/workflow/steps/{step_id}/override")
def override_step(cid: int, step_id: int, body: OverrideIn, db: Session = Depends(get_db, scope="function"),
                  u: User = Depends(require("workflow.override"))):
    c = _get(db, Component, cid, "Component")
    step = next((s for s in c.steps if s.id == step_id), None)
    if not step:
        raise HTTPException(404, "Step not found")
    wf.override_dependency(db, step, u, body.reason)
    audit(db, u, "workflow.override", "component_process", step.id, {"reason": body.reason})
    emit(db, "workflow.changed", {"component_id": c.id}, permission="orders.read")
    return comp_out(c, steps=True)


@router.get("/components/{cid}/workflow/history")
def workflow_history(cid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    _get(db, Component, cid, "Component")
    rows = db.scalars(select(WorkflowHistory).where(WorkflowHistory.component_id == cid).order_by(WorkflowHistory.id))
    return [{"id": r.id, "action": r.action, "detail": r.detail, "user_id": r.user_id, "at": r.created_at} for r in rows]


# ----------------------------------------------------------------------------- material reservation
@router.post("/orders/{oid}/reserve-material")
def reserve_material(oid: int, body: ReserveIn, db: Session = Depends(get_db, scope="function"),
                     u: User = Depends(require("orders.write", "inventory.write"))):
    o = _get(db, Order, oid, "Order")
    res = inv.check_and_reserve(db, order_comps(db, o.id), u, body.utilization, body.dry_run)
    audit(db, u, "order.reserve_material", "order", o.id, {"dry_run": body.dry_run, "shortage": res["has_shortage"]})
    return res


# ----------------------------------------------------------------------------- duplication
@router.post("/orders/{oid}/duplicate", status_code=201)
def duplicate_order(oid: int, body: DuplicateIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("orders.write"))):
    src = _get(db, Order, oid, "Order")
    if db.scalar(select(Order).where(Order.order_number == body.new_order_number)):
        raise HTTPException(409, "Order number already exists")
    company_id = body.company_id or src.company_id
    _get(db, Company, company_id, "Company")
    if body.date_shift_days is not None:
        shift = timedelta(days=body.date_shift_days)
    elif body.expected_delivery and src.expected_delivery:
        shift = body.expected_delivery - src.expected_delivery  # keep suborder/component dates in step with the order
    else:
        shift = None

    def shifted(d):
        return d + shift if (d and shift) else d

    new = Order(order_number=body.new_order_number, company_id=company_id, priority=src.priority,
                category=src.category, description=src.description, status="open",
                expected_delivery=body.expected_delivery or shifted(src.expected_delivery))
    if body.received_date:
        new.received_date = body.received_date
    db.add(new)
    db.flush()
    id_map = {}
    for i, s in enumerate(src.suborders, start=1):
        num = body.new_order_number + s.suborder_number[len(src.order_number):] \
            if s.suborder_number.startswith(src.order_number) and len(s.suborder_number) > len(src.order_number) \
            else f"{body.new_order_number}-S{i}"
        if db.scalar(select(Suborder).where(Suborder.suborder_number == num)):
            num = f"{num}-{new.id}"  # guarantee uniqueness
        ns = Suborder(order_id=new.id, suborder_number=num, priority=s.priority, description=s.description,
                      delivery_date=shifted(s.delivery_date))
        db.add(ns)
        db.flush()
        for c in s.components:
            qty = body.quantity_overrides.get(str(c.id))
            if qty is None:
                qty = max(int((Decimal(c.required_qty) * body.quantity_multiplier).to_integral_value()), 1) \
                    if body.quantity_multiplier else c.required_qty
            nc = Component(suborder_id=ns.id, name=c.name, drawing_number=c.drawing_number, pdf_name=c.pdf_name, material_id=c.material_id,
                           thickness_mm=c.thickness_mm, length_mm=c.length_mm, width_mm=c.width_mm, required_qty=qty,
                           delivery_date=shifted(c.delivery_date), priority=c.priority,
                           bending_required=c.bending_required, bending_source=c.bending_source)
            db.add(nc)
            db.flush()
            id_map[c.id] = nc.id
            if body.include_workflow:  # same stages/order/enabled flags; ALL progress and assignments start fresh
                for st in sorted(c.steps, key=lambda x: x.sequence):
                    nc.steps.append(ComponentProcess(process_id=st.process_id, sequence=st.sequence,
                                                     is_enabled=st.is_enabled, required_qty=qty))
                db.flush()
                wf.log_history(db, nc, u, "created", {"duplicated_from_component": c.id})
            else:
                wf.build_default_workflow(db, nc, u)
    from app.models import OrderDrawingFolder           # V4.2: the copy uses the same drawing folder(s) and picks up exact matches
    for link in db.scalars(select(OrderDrawingFolder).where(OrderDrawingFolder.order_id == src.id)).all():
        db.add(OrderDrawingFolder(order_id=new.id, folder_id=link.folder_id, subpath=link.subpath, linked_by=u.id))
    db.flush()
    from app.services.order_drawings import auto_link_order
    auto_link_order(db, u, new)
    audit(db, u, "order.duplicate", "order", new.id, {"from": src.id, "components": len(id_map)})
    emit(db, "order.created", {"order_id": new.id}, permission="orders.read")
    db.refresh(new)
    return {**order_out(db, new, detail=True), "component_id_map": {str(k): v for k, v in id_map.items()}}
