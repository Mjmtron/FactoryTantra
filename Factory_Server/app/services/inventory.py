"""Inventory engine. The ONLY code allowed to change InventoryItem quantity/weight/reserved columns.

Rules enforced here (and by DB CHECK constraints as a second line of defence):
  * row lock (SELECT ... FOR UPDATE) so concurrent phones cannot race
  * available = quantity - reserved; nothing may take stock that is reserved for someone else
  * every change appends an immutable InventoryTransaction (DB trigger forbids UPDATE/DELETE)
  * client_op_id makes retries/offline replays idempotent (no duplicate transactions)
"""
import math
from decimal import Decimal, ROUND_HALF_UP
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.models import (Component, InventoryItem, InventoryTransaction, MaterialReservation, User)
from app.services.events import emit
from app.services.notify import notify_permission

D = Decimal
Q3 = D("0.001")


def q(x) -> Decimal:
    return D(str(x)).quantize(Q3, rounding=ROUND_HALF_UP)


def sheet_weight_kg(item: InventoryItem) -> Decimal:
    """Weight of ONE sheet from geometry x material density; 0 if unknown."""
    if item.length_mm and item.width_mm and item.thickness_mm and item.material:
        vol_cm3 = (item.length_mm * item.width_mm * item.thickness_mm) / D(1000)
        return q(vol_cm3 * item.material.density_g_cm3 / D(1000))
    return D(0)


def _avg_unit_weight(item: InventoryItem) -> Decimal:
    if item.quantity > 0 and item.weight_kg > 0:
        return item.weight_kg / item.quantity
    return sheet_weight_kg(item)


_KINDS = {"add", "remove", "reserve", "release", "damage", "scrap", "consume", "transfer_in", "transfer_out",
          # v2.1 ledger vocabulary
          "purchase", "receipt", "return", "issue", "adjust_in", "adjust_out"}
_IN = ("add", "transfer_in", "purchase", "receipt", "return", "adjust_in")          # stock goes up
_OUT = ("remove", "damage", "scrap", "transfer_out", "issue", "adjust_out")          # stock goes down (free stock)


# Which postings count as "an administrator updated stock" (production consumption / reservations do not)
_XP_REF_TYPES = ("manual", "receipt", "department_issue", "department_return", "adjustment", "transfer")
_XP_KINDS = ("add", "remove", "purchase", "receipt", "return", "issue", "adjust_in", "adjust_out", "damage", "transfer_out")


def post_transaction(db: Session, item_id: int, kind: str, qty=0, weight=None, user: User | None = None,
                     ref_type: str = "manual", ref_id: int | None = None, note: str = "",
                     client_op_id: str | None = None, from_reservation: bool = False,
                     department_id: int | None = None, order_id: int | None = None, component_id: int | None = None,
                     employee_id: int | None = None, purpose: str = "", supplier: str = "", purchase_reference: str = "") -> InventoryTransaction:
    """Apply one stock movement atomically. `qty` is always positive; `kind` decides the sign."""
    if kind not in _KINDS:
        raise HTTPException(422, f"Unknown transaction kind '{kind}'")
    qty = q(qty)
    if qty <= 0:
        raise HTTPException(422, "Quantity must be greater than zero")

    if client_op_id:
        prior = db.scalar(select(InventoryTransaction).where(InventoryTransaction.client_op_id == client_op_id))
        if prior:
            return prior  # idempotent replay

    item = db.scalar(select(InventoryItem).where(InventoryItem.id == item_id).with_for_update(of=InventoryItem))
    if not item:
        raise HTTPException(404, "Inventory item not found")
    if item.is_archived and ref_type != "stock_removal" and kind in _IN:
        raise HTTPException(409, "This stock item was removed. Add it again to bring it back.")

    w = q(weight) if weight is not None else q(qty * _avg_unit_weight(item)) if kind not in _IN else \
        q(qty * sheet_weight_kg(item))
    dq = dw = dr = D(0)
    available = item.quantity - item.reserved_quantity

    if kind in _IN:
        dq, dw = qty, w
    elif kind in ("damage", "scrap") and from_reservation:
        if qty > item.reserved_quantity:
            raise HTTPException(409, "Write-off exceeds reserved quantity")
        dq, dw, dr = -qty, -min(w, item.weight_kg), -qty
    elif kind == "issue" and from_reservation:
        if qty > item.reserved_quantity:
            raise HTTPException(409, "Issue exceeds reserved quantity")
        dr = -qty
        dq, dw = -qty, -min(w, item.weight_kg)
    elif kind in _OUT:
        if qty > available:
            raise HTTPException(409, f"Insufficient available stock: need {qty}, available {available}")
        dq, dw = -qty, -min(w, item.weight_kg)
    elif kind == "reserve":
        if qty > available:
            raise HTTPException(409, f"Cannot reserve {qty}: only {available} available")
        dr = qty
    elif kind == "release":
        if qty > item.reserved_quantity:
            raise HTTPException(409, f"Cannot release {qty}: only {item.reserved_quantity} reserved")
        dr = -qty
    elif kind in ("consume", "issue"):
        # Consumption may draw from this order's reservation (from_reservation) or from free stock.
        if from_reservation:
            if qty > item.reserved_quantity:
                raise HTTPException(409, "Consumption exceeds reserved quantity")
            dr = -qty
        elif qty > available:
            raise HTTPException(409, f"Insufficient available stock: need {qty}, available {available}")
        dq, dw = -qty, -min(w, item.weight_kg)

    item.quantity += dq
    item.weight_kg += dw
    item.reserved_quantity += dr
    tx = InventoryTransaction(
        item_id=item.id, kind=kind, qty_delta=dq, weight_delta_kg=dw, reserved_delta=dr,
        qty_after=item.quantity, weight_after_kg=item.weight_kg, reserved_after=item.reserved_quantity,
        user_id=user.id if user else None, reference_type=ref_type, reference_id=ref_id, note=note,
        client_op_id=client_op_id, department_id=department_id, order_id=order_id, component_id=component_id, employee_id=employee_id,
        purpose=purpose, supplier=supplier, purchase_reference=purchase_reference)
    db.add(tx)
    try:
        db.flush()
    except IntegrityError as e:  # CHECK constraint or duplicate client_op_id raced us
        db.rollback()
        raise HTTPException(409, "Inventory update rejected by database constraints") from e

    emit(db, "inventory.changed", {"item_id": item.id, "quantity": item.quantity,
                                   "reserved": item.reserved_quantity, "kind": kind}, permission="inventory.read")
    if user is not None and ref_type in _XP_REF_TYPES and kind in _XP_KINDS:  # administrators earn XP for stock work
        from app.services.xp_awards import award_admin_activity
        award_admin_activity(db, user, "stock", f"{kind} {qty} x {item.name}")
    if item.min_stock > 0 and (item.quantity - item.reserved_quantity) <= item.min_stock:
        prev_avail = (item.quantity - dq) - (item.reserved_quantity - dr)
        if prev_avail > item.min_stock:  # only on the downward crossing, not on every movement
            notify_permission(db, "inventory.write", "low_stock", f"Low stock: {item.name}",
                              f"Available {item.quantity - item.reserved_quantity} {item.unit} "
                              f"(minimum {item.min_stock})", {"item_id": item.id})
    return tx


def transfer(db: Session, item_id: int, to_location: str, qty, user: User, note: str = "",
             client_op_id: str | None = None):
    """Move stock between storage locations: out of one item row, into the same-spec row at the target."""
    src = db.get(InventoryItem, item_id)
    if not src:
        raise HTTPException(404, "Inventory item not found")
    if src.storage_location == to_location:
        raise HTTPException(422, "Source and destination location are the same")
    dest = db.scalar(select(InventoryItem).where(
        InventoryItem.category_id == src.category_id, InventoryItem.name == src.name,
        InventoryItem.material_id.is_(src.material_id) if src.material_id is None else InventoryItem.material_id == src.material_id,
        InventoryItem.thickness_mm.is_(src.thickness_mm) if src.thickness_mm is None else InventoryItem.thickness_mm == src.thickness_mm,
        InventoryItem.length_mm.is_(src.length_mm) if src.length_mm is None else InventoryItem.length_mm == src.length_mm,
        InventoryItem.width_mm.is_(src.width_mm) if src.width_mm is None else InventoryItem.width_mm == src.width_mm,
        InventoryItem.storage_location == to_location))
    if dest is not None and dest.is_archived:
        dest.is_archived = False            # transferring into a removed row of the same spec brings it back
        dest.archived_at = None
    if not dest:
        dest = InventoryItem(category_id=src.category_id, name=src.name, material_id=src.material_id,
                             thickness_mm=src.thickness_mm, length_mm=src.length_mm, width_mm=src.width_mm,
                             quantity=0, weight_kg=0, reserved_quantity=0, unit=src.unit,
                             storage_location=to_location, min_stock=0)
        db.add(dest)
        db.flush()
    out = post_transaction(db, src.id, "transfer_out", qty, user=user, ref_type="transfer", ref_id=dest.id,
                           note=note, client_op_id=f"{client_op_id}:out" if client_op_id else None)
    post_transaction(db, dest.id, "transfer_in", qty, weight=-out.weight_delta_kg, user=user,
                     ref_type="transfer", ref_id=src.id, note=note,
                     client_op_id=f"{client_op_id}:in" if client_op_id else None)
    return src, dest


# ----------------------------------------------------------------------------------------------
# Order material planning
# ----------------------------------------------------------------------------------------------
def estimate_sheets(comp: Component, sheet_area_mm2: Decimal, utilization: Decimal) -> Decimal:
    """Sheet-equivalents needed for a component: part area x qty / (sheet area x nesting yield).
    This is an ESTIMATE used for reservation; true consumption is recorded at the cutting stage."""
    if not (comp.length_mm and comp.width_mm):
        return D(0)
    area = comp.length_mm * comp.width_mm * comp.required_qty
    return q(area / (sheet_area_mm2 * utilization))


def check_and_reserve(db: Session, components: list[Component], user: User, utilization=D("0.75"),
                      dry_run: bool = False) -> dict:
    """Check stock for components and (unless dry_run) reserve what is available.
    Returns per-component result incl. shortfall so the UI can show shortages."""
    report = []
    for comp in components:
        if comp.material_id is None or comp.thickness_mm is None:
            report.append({"component_id": comp.id, "status": "skipped", "reason": "no material/thickness"})
            continue
        existing = sum((r.quantity for r in db.scalars(select(MaterialReservation).where(
            MaterialReservation.component_id == comp.id, MaterialReservation.status == "active"))), D(0))
        items = db.scalars(select(InventoryItem).where(
            InventoryItem.material_id == comp.material_id, InventoryItem.thickness_mm == comp.thickness_mm,
            InventoryItem.category.has(tracks_sheets=True)).order_by(InventoryItem.id)).unique().all()
        if not items:
            report.append({"component_id": comp.id, "status": "no_stock_item", "needed": None, "reserved": 0})
            continue
        sheet_area = items[0].length_mm * items[0].width_mm if items[0].length_mm and items[0].width_mm else None
        if not sheet_area:
            report.append({"component_id": comp.id, "status": "skipped", "reason": "stock item has no sheet size"})
            continue
        need = estimate_sheets(comp, sheet_area, D(str(utilization))) - existing
        if need <= 0:
            report.append({"component_id": comp.id, "status": "already_reserved", "needed": 0, "reserved": existing})
            continue
        remaining, got = need, D(0)
        for it in items:
            locked = db.scalar(select(InventoryItem).where(InventoryItem.id == it.id).with_for_update(of=InventoryItem))
            avail = locked.quantity - locked.reserved_quantity
            take = min(avail, remaining)
            if take <= 0:
                continue
            if not dry_run:
                post_transaction(db, locked.id, "reserve", take, user=user, ref_type="component", ref_id=comp.id,
                                 note="Auto reservation for order")
                db.add(MaterialReservation(item_id=locked.id, component_id=comp.id, quantity=take))
            got += take
            remaining -= take
            if remaining <= 0:
                break
        report.append({"component_id": comp.id, "status": "reserved" if remaining <= 0 else "shortage",
                       "needed": need, "reserved": got, "shortfall": max(remaining, D(0)), "dry_run": dry_run})
    shortages = [r for r in report if r["status"] in ("shortage", "no_stock_item")]
    if shortages and not dry_run:
        notify_permission(db, "inventory.write", "material_shortage",
                          f"Material shortage on {len(shortages)} component(s)", "", {"components": [s["component_id"] for s in shortages]})
    return {"results": report, "has_shortage": bool(shortages)}


def release_component_reservations(db: Session, comp_id: int, user: User, note: str = "Released"):
    for r in db.scalars(select(MaterialReservation).where(
            MaterialReservation.component_id == comp_id, MaterialReservation.status == "active")):
        left = r.quantity - r.consumed
        if left > 0:
            post_transaction(db, r.item_id, "release", left, user=user, ref_type="component", ref_id=comp_id, note=note)
        r.status = "released"
