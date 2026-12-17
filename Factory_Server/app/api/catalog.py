"""Configuration data the owner/admin can edit at runtime: materials, inventory categories, processes, machines."""
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.api.deps import current_user, require
from app.core.db import get_db
from app.models import (ComponentProcess, Department, DepartmentProcess, InventoryCategory, Machine, MachineDowntime,
                        MachineMaintenance, Material, MaterialThickness, Process, User)
from app.schemas.core import (CategoryIn, FaultReportIn, MachineIn, MachineStatusIn, MaintenanceIn, MaterialIn,
                              MaterialPatch, ProcessIn, ProcessPatch)
from app.services.audit import audit
from app.services.events import emit
from app.services.notify import notify_permission

router = APIRouter(tags=["catalog"])


def _mat(m: Material, db: Session | None = None):
    out = {"id": m.id, "name": m.name, "grade": m.grade, "family": m.family or m.name, "density_g_cm3": m.density_g_cm3,
           "min_thickness_mm": m.min_thickness_mm, "max_thickness_mm": m.max_thickness_mm, "is_active": m.is_active}
    if db is not None:
        out["thicknesses_mm"] = [t for t in db.scalars(select(MaterialThickness.thickness_mm)
                                                       .where(MaterialThickness.material_id == m.id).order_by(MaterialThickness.thickness_mm))]
    return out


def _check_range(lo, hi):
    if lo is not None and hi is not None and lo > hi:
        raise HTTPException(422, "Minimum thickness cannot exceed maximum thickness")


def _proc(db: Session, p: Process):
    depts = list(db.scalars(select(DepartmentProcess.department_id).where(DepartmentProcess.process_id == p.id)))
    return {"id": p.id, "name": p.name, "default_sequence": p.default_sequence, "is_enabled": p.is_enabled,
            "is_optional": p.is_optional, "is_default": p.is_default, "requires_machine": p.requires_machine,
            "consumes_material": p.consumes_material, "is_final": p.is_final, "complexity": p.complexity,
            "std_minutes_per_piece": float(p.std_minutes_per_piece), "config": p.config, "department_ids": depts}


# ---- materials ----------------------------------------------------------------------------------
@router.get("/materials")
def list_materials(db: Session = Depends(get_db, scope="function"), _=Depends(current_user)):
    return [_mat(m, db) for m in db.scalars(select(Material).order_by(Material.name))]


@router.post("/materials", status_code=201)
def create_material(body: MaterialIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("materials.configure"))):
    if db.scalar(select(Material).where(func.lower(Material.name) == body.name.lower())):
        raise HTTPException(409, "Material already exists")
    _check_range(body.min_thickness_mm, body.max_thickness_mm)
    if body.family and db.scalar(select(Material).where(func.lower(Material.family) == body.family.lower(),
                                                        func.lower(Material.grade) == body.grade.lower())):
        raise HTTPException(409, f"{body.family} grade '{body.grade}' already exists")
    m = Material(**body.model_dump())
    db.add(m)
    db.flush()
    audit(db, u, "material.create", "material", m.id, body.model_dump(mode="json"))
    return _mat(m, db)


@router.patch("/materials/{mid}")
def patch_material(mid: int, body: MaterialPatch, db: Session = Depends(get_db, scope="function"),
                   u: User = Depends(require("materials.configure"))):
    m = db.get(Material, mid)
    if not m:
        raise HTTPException(404, "Material not found")
    d = body.model_dump(exclude_unset=True)
    _check_range(d.get("min_thickness_mm", m.min_thickness_mm), d.get("max_thickness_mm", m.max_thickness_mm))
    for k, v in d.items():
        setattr(m, k, v)
    audit(db, u, "material.update", "material", m.id, body.model_dump(exclude_unset=True, mode="json"))
    return _mat(m, db)


class ThicknessesIn(BaseModel):
    thicknesses_mm: list[Decimal] = Field(max_length=200)


@router.put("/materials/{mid}/thicknesses")
def set_thicknesses(mid: int, body: ThicknessesIn, db: Session = Depends(get_db, scope="function"),
                    u: User = Depends(require("materials.configure"))):
    """Replace the configured thickness list of a material+grade. Values must lie inside its specification range."""
    m = db.get(Material, mid)
    if not m:
        raise HTTPException(404, "Material not found")
    vals = sorted({Decimal(str(t)).quantize(Decimal("0.01")) for t in body.thicknesses_mm})
    for t in vals:
        if t <= 0 or (m.min_thickness_mm is not None and t < m.min_thickness_mm) or (m.max_thickness_mm is not None and t > m.max_thickness_mm):
            raise HTTPException(422, f"{t} mm is outside the range {m.min_thickness_mm}-{m.max_thickness_mm} mm for {m.name}")
    for row in db.scalars(select(MaterialThickness).where(MaterialThickness.material_id == mid)):
        db.delete(row)
    db.flush()
    for t in vals:
        db.add(MaterialThickness(material_id=mid, thickness_mm=t))
    audit(db, u, "material.thicknesses", "material", mid, {"thicknesses_mm": [str(t) for t in vals]})
    db.flush()
    return _mat(m, db)


# ---- inventory categories -------------------------------------------------------------------------
@router.get("/inventory-categories")
def list_categories(db: Session = Depends(get_db, scope="function"), _=Depends(current_user)):
    return [{"id": c.id, "name": c.name, "tracks_sheets": c.tracks_sheets}
            for c in db.scalars(select(InventoryCategory).order_by(InventoryCategory.name))]


@router.post("/inventory-categories", status_code=201)
def create_category(body: CategoryIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("system.configure"))):
    if db.scalar(select(InventoryCategory).where(func.lower(InventoryCategory.name) == body.name.lower())):
        raise HTTPException(409, "Category already exists")
    c = InventoryCategory(**body.model_dump())
    db.add(c)
    db.flush()
    audit(db, u, "inventory_category.create", "inventory_category", c.id)
    return {"id": c.id, "name": c.name, "tracks_sheets": c.tracks_sheets}


# ---- processes (manufacturing stages) ----------------------------------------------------------
@router.get("/processes")
def list_processes(db: Session = Depends(get_db, scope="function"), _=Depends(current_user)):
    return [_proc(db, p) for p in db.scalars(select(Process).order_by(Process.default_sequence, Process.id))]


@router.post("/processes", status_code=201)
def create_process(body: ProcessIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("workflow.configure"))):
    if db.scalar(select(Process).where(func.lower(Process.name) == body.name.lower())):
        raise HTTPException(409, "Process already exists")
    data = body.model_dump(exclude={"department_ids"})
    if data["default_sequence"] is None:
        data["default_sequence"] = (db.scalar(select(func.max(Process.default_sequence))) or 0) + 10
    p = Process(**data)
    db.add(p)
    db.flush()
    _set_depts(db, p, body.department_ids)
    audit(db, u, "process.create", "process", p.id, {"name": p.name})
    return _proc(db, p)


def _set_depts(db: Session, p: Process, ids: list[int]):
    if ids and len(db.scalars(select(Department.id).where(Department.id.in_(ids))).all()) != len(set(ids)):
        raise HTTPException(422, "Unknown department id")
    for row in db.scalars(select(DepartmentProcess).where(DepartmentProcess.process_id == p.id)):
        db.delete(row)
    db.flush()
    for did in set(ids):
        db.add(DepartmentProcess(department_id=did, process_id=p.id))


@router.patch("/processes/{pid}")
def patch_process(pid: int, body: ProcessPatch, db: Session = Depends(get_db, scope="function"),
                  u: User = Depends(require("workflow.configure"))):
    p = db.get(Process, pid)
    if not p:
        raise HTTPException(404, "Process not found")
    d = body.model_dump(exclude_unset=True)
    if "name" in d and db.scalar(select(Process).where(func.lower(Process.name) == d["name"].lower(), Process.id != pid)):
        raise HTTPException(409, "Another process already has that name")
    if "department_ids" in d:
        _set_depts(db, p, d.pop("department_ids") or [])
    for k, v in d.items():
        setattr(p, k, v)
    audit(db, u, "process.update", "process", p.id, body.model_dump(exclude_unset=True))
    return _proc(db, p)


@router.delete("/processes/{pid}", status_code=204)
def delete_process(pid: int, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("workflow.configure"))):
    p = db.get(Process, pid)
    if not p:
        raise HTTPException(404, "Process not found")
    if db.scalar(select(func.count()).select_from(ComponentProcess).where(ComponentProcess.process_id == pid)):
        raise HTTPException(409, "Process is used by components; disable it instead of deleting")
    for row in db.scalars(select(DepartmentProcess).where(DepartmentProcess.process_id == pid)):
        db.delete(row)
    db.delete(p)
    audit(db, u, "process.delete", "process", pid, {"name": p.name})


@router.put("/processes/order")
def reorder_processes(body: dict, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("workflow.configure"))):
    ids = body.get("process_ids") or []
    procs = {p.id: p for p in db.scalars(select(Process))}
    if sorted(ids) != sorted(procs):
        raise HTTPException(422, "process_ids must list every process exactly once")
    for i, pid in enumerate(ids, start=1):
        procs[pid].default_sequence = i * 10
    audit(db, u, "process.reorder", "process", "", {"order": ids})
    return [_proc(db, procs[i]) for i in ids]


# ---- machines ------------------------------------------------------------------------------------
def _mach(m: Machine):
    return {"id": m.id, "name": m.name, "category": m.category, "status": m.status, "department_id": m.department_id}


@router.get("/machines")
def list_machines(db: Session = Depends(get_db, scope="function"), _=Depends(require("machines.read"))):
    return [_mach(m) for m in db.scalars(select(Machine).where(Machine.is_active.is_(True)).order_by(Machine.name))]


@router.post("/machines", status_code=201)
def create_machine(body: MachineIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("machines.write"))):
    clash = db.scalar(select(Machine).where(func.lower(Machine.name) == body.name.lower()))
    if clash and clash.is_active:
        raise HTTPException(409, "Machine already exists")
    if clash:                                   # a retired machine with this name: bring it back instead of failing on the unique name
        clash.is_active = True
        clash.status = "operational"
        for k, v in body.model_dump().items():
            setattr(clash, k, v)
        db.flush()
        audit(db, u, "machine.restore", "machine", clash.id)
        return _mach(clash)
    m = Machine(**body.model_dump())
    db.add(m)
    db.flush()
    audit(db, u, "machine.create", "machine", m.id)
    return _mach(m)


@router.delete("/machines/{mid}")
def delete_machine(mid: int, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("machines.write"))):
    """Remove a machine. Erased when nothing refers to it, otherwise retired (hidden) because production history names it."""
    from app.services.removal import delete_machine as _delete
    m = db.get(Machine, mid)
    if not m:
        raise HTTPException(404, "Machine not found")
    return _delete(db, m, u)


class MachinePatchIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    category: str | None = None
    department_id: int | None = None
    clear_department: bool = False


@router.patch("/machines/{mid}")
def update_machine(mid: int, body: MachinePatchIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("machines.write"))):
    """v4.1: rename a machine / change its category or department. Status changes keep their own audited endpoint."""
    m = db.get(Machine, mid)
    if not m or not m.is_active:
        raise HTTPException(404, "Machine not found")
    changes = {}
    if body.name is not None:
        name = body.name.strip()
        if not name:
            raise HTTPException(422, "name required")
        if db.scalar(select(Machine).where(func.lower(Machine.name) == name.lower(), Machine.id != mid)):
            raise HTTPException(409, "Another machine has that name")
        m.name = changes["name"] = name
    if body.category is not None:
        m.category = changes["category"] = body.category.strip()
    if body.clear_department:
        m.department_id = None
        changes["department_id"] = None
    elif body.department_id is not None:
        if not db.get(Department, body.department_id):
            raise HTTPException(422, "Unknown department")
        m.department_id = changes["department_id"] = body.department_id
    audit(db, u, "machine.update", "machine", mid, changes)
    db.flush()
    return _mach(m)


@router.post("/machines/{mid}/report-fault")
def report_fault(mid: int, body: FaultReportIn, db: Session = Depends(get_db, scope="function"),
                 u: User = Depends(require("machines.report"))):
    m = db.get(Machine, mid)
    if not m:
        raise HTTPException(404, "Machine not found")
    if m.status != "faulty":
        m.status = "faulty"
        db.add(MachineDowntime(machine_id=m.id, reason=body.reason, reported_by=u.id))
    notify_permission(db, "machines.write", "machine_fault", f"Machine fault: {m.name}", body.reason,
                      {"machine_id": m.id})
    emit(db, "machine.changed", {"machine_id": m.id, "status": m.status}, permission="machines.read")
    audit(db, u, "machine.fault", "machine", m.id, {"reason": body.reason})
    return _mach(m)


@router.post("/machines/{mid}/status")
def set_machine_status(mid: int, body: MachineStatusIn, db: Session = Depends(get_db, scope="function"),
                       u: User = Depends(require("machines.write"))):
    from datetime import datetime, timezone
    m = db.get(Machine, mid)
    if not m:
        raise HTTPException(404, "Machine not found")
    was_down = m.status in ("faulty", "maintenance")
    m.status = body.status
    now = datetime.now(timezone.utc)
    if body.status in ("faulty", "maintenance") and not was_down:
        db.add(MachineDowntime(machine_id=m.id, reason=body.reason, reported_by=u.id))
    if body.status in ("operational", "idle"):  # back up: close any open downtime record
        for d in db.scalars(select(MachineDowntime).where(MachineDowntime.machine_id == m.id,
                                                          MachineDowntime.ended_at.is_(None))):
            d.ended_at = now
    emit(db, "machine.changed", {"machine_id": m.id, "status": m.status}, permission="machines.read")
    audit(db, u, "machine.status", "machine", m.id, {"status": body.status})
    return _mach(m)


@router.post("/machines/{mid}/maintenance", status_code=201)
def add_maintenance(mid: int, body: MaintenanceIn, db: Session = Depends(get_db, scope="function"),
                    u: User = Depends(require("machines.write"))):
    if not db.get(Machine, mid):
        raise HTTPException(404, "Machine not found")
    row = MachineMaintenance(machine_id=mid, description=body.description, performed_by=u.id)
    db.add(row)
    db.flush()
    return {"id": row.id, "machine_id": mid, "description": row.description}


@router.get("/machines/{mid}/history")
def machine_history(mid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("machines.read"))):
    if not db.get(Machine, mid):
        raise HTTPException(404, "Machine not found")
    return {
        "maintenance": [{"at": r.performed_at, "description": r.description} for r in db.scalars(
            select(MachineMaintenance).where(MachineMaintenance.machine_id == mid).order_by(MachineMaintenance.performed_at.desc()))],
        "downtime": [{"started_at": r.started_at, "ended_at": r.ended_at, "reason": r.reason} for r in db.scalars(
            select(MachineDowntime).where(MachineDowntime.machine_id == mid).order_by(MachineDowntime.started_at.desc()))]}
