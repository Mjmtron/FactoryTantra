"""Sheet inventory (material -> grade -> thickness -> size -> quantity), sheet sizes, department issue/return, adjustments."""
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.api.deps import current_user, require
from app.core.db import get_db
from app.models import InventoryItem, Material, MaterialThickness, SheetSize, User
from app.services import inventory as inv
from app.services import sheets as sh
from app.services.audit import audit

router = APIRouter(tags=["sheet-inventory"])
D = Decimal


class SizeIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    length_mm: Decimal = Field(gt=0, le=20000)
    width_mm: Decimal = Field(gt=0, le=20000)


class SizePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    is_active: bool | None = None


def size_out(s: SheetSize) -> dict:
    return {"id": s.id, "name": s.name, "length_mm": s.length_mm, "width_mm": s.width_mm, "is_standard": s.is_standard,
            "is_active": s.is_active, "area_m2": (s.length_mm * s.width_mm / D(1_000_000)).quantize(D("0.0001"))}


@router.get("/sheet-sizes")
def list_sizes(db: Session = Depends(get_db, scope="function"), _=Depends(current_user)):
    return [size_out(s) for s in db.scalars(select(SheetSize).order_by(SheetSize.is_standard.desc(), SheetSize.length_mm))]


@router.post("/sheet-sizes", status_code=201)
def create_size(body: SizeIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("materials.configure"))):
    l, w = max(body.length_mm, body.width_mm), min(body.length_mm, body.width_mm)
    if db.scalar(select(SheetSize).where(func.lower(SheetSize.name) == body.name.lower())) or \
            db.scalar(select(SheetSize).where(SheetSize.length_mm == l, SheetSize.width_mm == w)):
        raise HTTPException(409, "A sheet size with that name or those dimensions already exists")
    s = SheetSize(name=body.name, length_mm=l, width_mm=w, is_standard=False)
    db.add(s)
    db.flush()
    audit(db, u, "sheet_size.create", "sheet_size", s.id, {"name": s.name, "length_mm": str(l), "width_mm": str(w)})
    return size_out(s)


@router.patch("/sheet-sizes/{sid}")
def patch_size(sid: int, body: SizePatch, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("materials.configure"))):
    s = db.get(SheetSize, sid)
    if not s:
        raise HTTPException(404, "Sheet size not found")
    d = body.model_dump(exclude_unset=True)
    if "name" in d and db.scalar(select(SheetSize).where(func.lower(SheetSize.name) == d["name"].lower(), SheetSize.id != sid)):
        raise HTTPException(409, "Another sheet size has that name")
    for k, v in d.items():
        setattr(s, k, v)
    audit(db, u, "sheet_size.update", "sheet_size", s.id, d)
    return size_out(s)


@router.get("/sheet-inventory/specs")
def specs(db: Session = Depends(get_db, scope="function"), _=Depends(current_user)):
    """Everything the ADD SHEET STOCK form needs for its dropdowns: families -> grades -> thicknesses, sizes, locations."""
    thick: dict[int, list] = {}
    for mid, t in db.execute(select(MaterialThickness.material_id, MaterialThickness.thickness_mm).order_by(MaterialThickness.thickness_mm)):
        thick.setdefault(mid, []).append(t)
    fams: dict[str, list] = {}
    for m in db.scalars(select(Material).where(Material.is_active.is_(True)).order_by(Material.name)):
        fams.setdefault(sh.display_family(m), []).append(
            {"material_id": m.id, "grade": m.grade, "name": m.name, "density_g_cm3": m.density_g_cm3,
             "min_thickness_mm": m.min_thickness_mm, "max_thickness_mm": m.max_thickness_mm,
             "thicknesses_mm": thick.get(m.id, [])})
    locs = sorted({l for (l,) in db.execute(select(InventoryItem.storage_location).where(InventoryItem.is_archived.is_(False)).distinct()) if l})
    return {"families": [{"family": f, "grades": g} for f, g in fams.items()],
            "sheet_sizes": [size_out(s) for s in db.scalars(select(SheetSize).where(SheetSize.is_active.is_(True))
                                                            .order_by(SheetSize.is_standard.desc(), SheetSize.length_mm))],
            "locations": locs, "units": {"dimensions": "mm", "thickness": "mm", "weight": "kg", "quantity": "sheets"}}


@router.get("/sheet-inventory")
def stock_list(material: str | None = None, material_id: int | None = None, grade: str | None = None,
               thickness_mm: Decimal | None = None, size_id: int | None = None, location: str | None = None,
               availability: str | None = None, db: Session = Depends(get_db, scope="function"),
               _=Depends(require("inventory.read"))):
    if availability not in (None, "in_stock", "out_of_stock", "low_stock"):
        raise HTTPException(422, "availability must be in_stock, out_of_stock or low_stock")
    return {"groups": sh.grouped(db, material, material_id, grade, thickness_mm, size_id, location, availability)}


class StockIn(BaseModel):
    material_id: int
    thickness_mm: Decimal
    sheet_size_id: int | None = None
    length_mm: Decimal | None = Field(default=None, gt=0)
    width_mm: Decimal | None = Field(default=None, gt=0)
    quantity: Decimal = Field(gt=0, le=1_000_000)
    location: str = Field(default="Main Store", max_length=100)
    supplier: str = Field(default="", max_length=150)
    purchase_reference: str = Field(default="", max_length=100)
    kind: str = Field(default="receipt", pattern="^(purchase|receipt)$")
    note: str = ""
    min_stock: Decimal | None = Field(default=None, ge=0)
    client_op_id: str | None = Field(default=None, max_length=64)


@router.post("/sheet-inventory/stock", status_code=201)
def add_stock(body: StockIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("inventory.write"))):
    m = db.get(Material, body.material_id)
    if not m or not m.is_active:
        raise HTTPException(422, "Unknown or inactive material")
    t = sh.check_thickness(m, body.thickness_mm)
    l, w, _size = sh.resolve_size(db, body.sheet_size_id, body.length_mm, body.width_mm)
    it = sh.find_or_create_item(db, m, t, l, w, body.location.strip())
    if body.min_stock is not None:
        it.min_stock = body.min_stock
    tx = inv.post_transaction(db, it.id, body.kind, body.quantity, user=u, ref_type="receipt", note=body.note,
                              client_op_id=body.client_op_id, supplier=body.supplier, purchase_reference=body.purchase_reference)
    audit(db, u, "sheet_stock.add", "inventory_item", it.id, {"qty": str(body.quantity), "kind": body.kind})
    db.refresh(it)
    return {"item": sh.row_out(it, list(db.scalars(select(SheetSize))), sh.damaged_by_item(db)), "transaction_id": tx.id,
            "thickness_configured": t in set(db.scalars(select(MaterialThickness.thickness_mm).where(MaterialThickness.material_id == m.id)))}


class IssueIn(BaseModel):
    item_id: int
    quantity: Decimal = Field(gt=0)
    department_id: int
    employee_id: int | None = None
    order_id: int | None = None
    component_id: int | None = None
    purpose: str = Field(min_length=3, max_length=300)
    from_reservation: bool = False
    note: str = ""
    client_op_id: str | None = Field(default=None, max_length=64)


def _sheet_item(db: Session, item_id: int) -> InventoryItem:
    it = db.get(InventoryItem, item_id)
    if not it or not it.category.tracks_sheets or it.is_archived:
        raise HTTPException(404, "Sheet stock item not found")
    return it


@router.post("/sheet-inventory/issue", status_code=201)
def issue(body: IssueIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("inventory.write"))):
    """Issue sheets from the store to a department (optionally against an order/component). Needs a live connection:
    stock is validated on the server and is never queued offline."""
    _sheet_item(db, body.item_id)
    oid, cid = sh.check_trace(db, body.order_id, body.component_id, body.department_id, body.employee_id)
    tx = inv.post_transaction(db, body.item_id, "issue", body.quantity, user=u, ref_type="department_issue", note=body.note,
                              client_op_id=body.client_op_id, from_reservation=body.from_reservation, department_id=body.department_id,
                              employee_id=body.employee_id, order_id=oid, component_id=cid, purpose=body.purpose)
    audit(db, u, "sheet_stock.issue", "inventory_item", body.item_id, {"qty": str(body.quantity), "department_id": body.department_id,
                                                                    "order_id": oid, "component_id": cid})
    db.refresh(tx)
    return {"transaction_id": tx.id, "qty_after": tx.qty_after, "reserved_after": tx.reserved_after}


class ReturnIn(BaseModel):
    item_id: int
    quantity: Decimal = Field(gt=0)
    department_id: int
    order_id: int | None = None
    component_id: int | None = None
    purpose: str = Field(default="Returned to store", max_length=300)
    client_op_id: str | None = Field(default=None, max_length=64)


@router.post("/sheet-inventory/return", status_code=201)
def return_stock(body: ReturnIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("inventory.write"))):
    _sheet_item(db, body.item_id)
    oid, cid = sh.check_trace(db, body.order_id, body.component_id, body.department_id, None)
    # A department cannot return more than it was issued/consumed net, so the report can never go negative.
    from app.services.reports import department_net_sheets
    if body.quantity > department_net_sheets(db, body.item_id, body.department_id, oid, cid):
        raise HTTPException(409, "That department has not been issued that many sheets of this item (net of earlier returns)")
    tx = inv.post_transaction(db, body.item_id, "return", body.quantity, user=u, ref_type="department_return",
                              client_op_id=body.client_op_id, department_id=body.department_id, order_id=oid, component_id=cid,
                              purpose=body.purpose)
    audit(db, u, "sheet_stock.return", "inventory_item", body.item_id, {"qty": str(body.quantity), "department_id": body.department_id})
    return {"transaction_id": tx.id, "qty_after": tx.qty_after}


class AdjustIn(BaseModel):
    delta: Decimal | None = None          # +n or -n sheets
    new_quantity: Decimal | None = Field(default=None, ge=0)
    reason: str = Field(min_length=3, max_length=300)
    client_op_id: str | None = Field(default=None, max_length=64)


@router.post("/sheet-inventory/{item_id}/adjust", status_code=201)
def adjust(item_id: int, body: AdjustIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("inventory.write"))):
    """Corrections are NEW ledger rows (adjust_in / adjust_out); history is never edited."""
    if (body.delta is None) == (body.new_quantity is None):
        raise HTTPException(422, "Give exactly one of delta or new_quantity")
    _sheet_item(db, item_id)
    locked = db.scalar(select(InventoryItem).where(InventoryItem.id == item_id).with_for_update(of=InventoryItem))
    delta = body.delta if body.delta is not None else body.new_quantity - locked.quantity
    if delta == 0:
        raise HTTPException(422, "Nothing to adjust: the quantity is already that value")
    tx = inv.post_transaction(db, item_id, "adjust_in" if delta > 0 else "adjust_out", abs(delta), user=u, ref_type="adjustment",
                              note=body.reason, purpose=body.reason, client_op_id=body.client_op_id)
    audit(db, u, "sheet_stock.adjust", "inventory_item", item_id, {"delta": str(delta), "reason": body.reason})
    return {"transaction_id": tx.id, "qty_after": tx.qty_after, "delta": delta}
