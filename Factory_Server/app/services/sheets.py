"""Sheet inventory: MATERIAL -> GRADE -> THICKNESS -> SHEET SIZE -> QUANTITY.

Units, never mixed: dimensions and thickness in millimetres, weight in kilograms, quantity in sheets, area in m2.
All stock movements still go through services.inventory.post_transaction (row lock + immutable ledger row)."""
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.models import (Component, Department, InventoryCategory, InventoryItem, InventoryTransaction, Material,
                        MaterialThickness, SheetSize, User)
from app.services import inventory as inv

D = Decimal


def display_family(m: Material) -> str:
    return m.family or m.name


def material_label(m: Material) -> str:
    return m.name


def resolve_size(db: Session, size_id: int | None, length_mm, width_mm) -> tuple[Decimal, Decimal, SheetSize | None]:
    """A named size OR custom millimetre dimensions. Returned as (long side, short side)."""
    if size_id:
        s = db.get(SheetSize, size_id)
        if not s or not s.is_active:
            raise HTTPException(422, "Unknown or inactive sheet size")
        return s.length_mm, s.width_mm, s
    if not (length_mm and width_mm):
        raise HTTPException(422, "Choose a sheet size or enter custom length and width (mm)")
    l, w = D(str(length_mm)), D(str(width_mm))
    if l <= 0 or w <= 0:
        raise HTTPException(422, "Sheet dimensions must be positive")
    l, w = max(l, w), min(l, w)
    named = db.scalar(select(SheetSize).where(SheetSize.length_mm == l, SheetSize.width_mm == w))
    return l, w, named


def check_thickness(m: Material, thickness) -> Decimal:
    t = D(str(thickness))
    if t <= 0:
        raise HTTPException(422, "Thickness must be positive (mm)")
    if m.min_thickness_mm is not None and t < m.min_thickness_mm or m.max_thickness_mm is not None and t > m.max_thickness_mm:
        raise HTTPException(422, f"{m.name}: thickness must be between {m.min_thickness_mm} and {m.max_thickness_mm} mm "
                                 "(change the specification range under materials if this is intentional)")
    return t


def sheets_category(db: Session) -> InventoryCategory:
    c = db.scalar(select(InventoryCategory).where(InventoryCategory.tracks_sheets.is_(True)).order_by(InventoryCategory.id))
    if not c:
        raise HTTPException(409, "No inventory category tracks sheets - create one first")
    return c


def fmt_mm(x) -> str:
    return f"{D(x).normalize():f}"


def item_name(m: Material, thickness, l, w) -> str:
    return f"{m.name} {fmt_mm(thickness)}mm {fmt_mm(l)}x{fmt_mm(w)}"


def find_or_create_item(db: Session, m: Material, thickness, l, w, location: str) -> InventoryItem:
    cat = sheets_category(db)

    def lookup():
        return db.scalar(select(InventoryItem).where(
            InventoryItem.category_id == cat.id, InventoryItem.material_id == m.id, InventoryItem.thickness_mm == thickness,
            InventoryItem.length_mm == l, InventoryItem.width_mm == w, InventoryItem.storage_location == location))
    it = lookup()
    if it:
        if it.is_archived:                 # re-adding a removed sheet spec brings the old row back (history intact)
            it.is_archived = False
            it.archived_at = None
        return it
    try:
        with db.begin_nested():
            it = InventoryItem(category_id=cat.id, name=item_name(m, thickness, l, w), material_id=m.id, thickness_mm=thickness,
                               length_mm=l, width_mm=w, quantity=0, weight_kg=0, reserved_quantity=0, unit="sheet",
                               storage_location=location, min_stock=0)
            db.add(it)
            db.flush()
    except IntegrityError:  # another request created the same row a moment ago
        it = lookup()
        if not it:
            raise
    return it


def check_trace(db: Session, order_id, component_id, department_id, employee_id) -> tuple:
    """Validate and complete order/component/department/employee references for a stock movement."""
    if department_id and not db.get(Department, department_id):
        raise HTTPException(422, "Unknown department")
    if employee_id and not db.get(User, employee_id):
        raise HTTPException(422, "Unknown employee")
    if component_id:
        comp = db.get(Component, component_id)
        if not comp:
            raise HTTPException(422, "Unknown component")
        oid = comp.suborder.order_id
        if order_id and order_id != oid:
            raise HTTPException(422, "The component does not belong to that order")
        order_id = oid
    elif order_id:
        from app.models import Order
        if not db.get(Order, order_id):
            raise HTTPException(422, "Unknown order")
    return order_id, component_id


def damaged_by_item(db: Session) -> dict[int, Decimal]:
    rows = db.execute(select(InventoryTransaction.item_id, func.sum(-InventoryTransaction.qty_delta))
                      .where(InventoryTransaction.kind == "damage").group_by(InventoryTransaction.item_id))
    return {i: D(s or 0) for i, s in rows}


def used_by_item(db: Session) -> dict[int, Decimal]:
    """v4.1: sheets USED = consumed by production + issued to departments, net of returns. Read from the ledger, never stored."""
    rows = db.execute(select(InventoryTransaction.item_id, InventoryTransaction.kind, func.sum(InventoryTransaction.qty_delta))
                      .where(InventoryTransaction.kind.in_(["consume", "issue", "return"]),
                             InventoryTransaction.reference_type.is_distinct_from("receipt"))
                      .group_by(InventoryTransaction.item_id, InventoryTransaction.kind))
    out: dict[int, Decimal] = {}
    for i, kind, qty in rows:
        out[i] = out.get(i, D(0)) + (D(qty or 0) * -1 if kind in ("consume", "issue") else -D(qty or 0))
    return out


def row_out(it: InventoryItem, sizes: list[SheetSize], damaged: dict[int, Decimal], used: dict[int, Decimal] | None = None) -> dict:
    area_m2 = (it.length_mm * it.width_mm / D(1_000_000)) if it.length_mm and it.width_mm else D(0)
    one = inv.sheet_weight_kg(it)
    size = next((s for s in sizes if s.length_mm == it.length_mm and s.width_mm == it.width_mm), None)
    m = it.material
    return {"item_id": it.id, "material_id": it.material_id, "material": m.name if m else None,
            "family": display_family(m) if m else None, "grade": m.grade if m else None,
            "thickness_mm": it.thickness_mm, "length_mm": it.length_mm, "width_mm": it.width_mm,
            "size_name": size.name if size else f"{fmt_mm(it.length_mm)} x {fmt_mm(it.width_mm)} mm (custom)",
            "storage_location": it.storage_location,
            "quantity": it.quantity, "reserved_quantity": it.reserved_quantity, "available_quantity": it.available_quantity,
            "damaged_quantity": damaged.get(it.id, D(0)), "used_quantity": (used or {}).get(it.id, D(0)),
            "sheet_area_m2": area_m2.quantize(D("0.0001")), "total_area_m2": (area_m2 * it.quantity).quantize(D("0.0001")),
            "sheet_weight_kg": one, "total_weight_kg": it.weight_kg, "min_stock": it.min_stock,
            "low_stock": it.min_stock > 0 and it.available_quantity <= it.min_stock}


def grouped(db: Session, material: str | None = None, material_id: int | None = None, grade: str | None = None,
            thickness_mm=None, size_id: int | None = None, location: str | None = None,
            availability: str | None = None) -> list[dict]:
    cat = sheets_category(db)
    sizes = list(db.scalars(select(SheetSize)))
    damaged = damaged_by_item(db)
    used = used_by_item(db)
    q = select(InventoryItem).where(InventoryItem.category_id == cat.id, InventoryItem.is_archived.is_(False))
    if material_id:
        q = q.where(InventoryItem.material_id == material_id)
    if thickness_mm is not None:
        q = q.where(InventoryItem.thickness_mm == D(str(thickness_mm)))
    if location:
        q = q.where(func.lower(InventoryItem.storage_location) == location.lower())
    if size_id:
        s = db.get(SheetSize, size_id)
        if not s:
            raise HTTPException(422, "Unknown sheet size")
        q = q.where(InventoryItem.length_mm == s.length_mm, InventoryItem.width_mm == s.width_mm)
    rows = []
    for it in db.scalars(q).unique():
        m = it.material
        if material and material.lower() not in (display_family(m).lower(), m.name.lower()):
            continue
        if grade and (m.grade or "").lower() != grade.lower():
            continue
        r = row_out(it, sizes, damaged, used)
        if availability == "in_stock" and r["available_quantity"] <= 0:
            continue
        if availability == "out_of_stock" and r["available_quantity"] > 0:
            continue
        if availability == "low_stock" and not r["low_stock"]:
            continue
        rows.append(r)
    groups: dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: (r["family"].lower(), r["grade"] or "", r["thickness_mm"], r["length_mm"], r["storage_location"])):
        g = groups.setdefault(r["family"], {"family": r["family"], "items": [], "totals": {
            "quantity": D(0), "reserved_quantity": D(0), "available_quantity": D(0), "damaged_quantity": D(0), "used_quantity": D(0), "total_weight_kg": D(0),
            "total_area_m2": D(0)}})
        g["items"].append(r)
        for k in g["totals"]:
            g["totals"][k] += r[k]
    return list(groups.values())
