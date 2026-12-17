"""v2.2 "remove" operations: orders, departments, machines and stock items.

Principle: the production / stock ledgers are immutable (database triggers), so anything that history points at can never be
physically erased. Each operation therefore does the strongest removal that is SAFE:
  * nothing references it            -> really deleted ("deleted": true)
  * history references it            -> archived / retired: hidden from every list and screen, history keeps its author
                                        and can be restored where that makes sense ("deleted": false, "archived": true)
Every call is audited. The response always says which of the two happened, so the app never over-promises.
"""
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import delete, func, select, update
import logging
from sqlalchemy.exc import DBAPIError, IntegrityError, InternalError
from sqlalchemy.orm import Session
from app.models import (AnomalyRecord, Attachment, Component, ComponentProcess, Department, DepartmentProcess, Employee, ExcelImportSession,
                        InventoryItem, InventoryTransaction, Machine, Order, ProductionCorrection, ProductionLog, Suborder, User)
from app.services import inventory as inv
from app.services.audit import audit
from app.services.events import emit

log = logging.getLogger("tantra.removal")
OPEN_STATUSES = ("open", "in_progress")


# ------------------------------------------------------------------------------------------------- orders
def _order_has_production(db: Session, order_id: int) -> bool:
    return bool(db.scalar(select(func.count()).select_from(ProductionLog)
                          .join(ComponentProcess, ProductionLog.component_process_id == ComponentProcess.id)
                          .join(Component, ComponentProcess.component_id == Component.id)
                          .join(Suborder, Component.suborder_id == Suborder.id).where(Suborder.order_id == order_id)))


def _history_blockers(db: Session, order_id: int, comp_ids: list[int], step_ids: list[int]) -> list[str]:
    """Records that the data-retention rules forbid erasing (immutable ledgers). Empty list = the order can be erased for good."""
    out = []
    if step_ids:
        if db.scalar(select(func.count()).select_from(ProductionLog).where(ProductionLog.component_process_id.in_(step_ids))):
            out.append("production history")
        if db.scalar(select(func.count()).select_from(ProductionCorrection).where(ProductionCorrection.component_process_id.in_(step_ids))):
            out.append("production corrections")
        if db.scalar(select(func.count()).select_from(AnomalyRecord).where(AnomalyRecord.component_process_id.in_(step_ids))):
            out.append("anomaly review records")
    if db.scalar(select(func.count()).select_from(InventoryTransaction).where(
            (InventoryTransaction.order_id == order_id) | (InventoryTransaction.component_id.in_(comp_ids or [-1])))):
        out.append("stock ledger entries")
    return out


def remove_order(db: Session, order: Order, actor: User, reason: str = "", permanent: bool = False) -> dict:
    """Default: move to the Bin (restorable). permanent=True erases when history allows.
    Remove a COMPLETED, CANCELLED or WRONG order - the order and everything that belongs only to it, in ONE transaction.
    * An order that is still running and already has production recorded must be cancelled first (so nobody removes live work
      by accident).
    * Nothing protected points at it   -> ERASED: the order, its sub-orders, parts, workflow steps and their history, pending
      tasks, task plans, attachments and reservations all go together; its numbers can be typed again. Excel import sessions
      stay as history with their order link cleared.
    * Production / stock-ledger history points at it (immutable by design) -> ARCHIVED (status 'removed', hidden everywhere,
      restorable). The order number AND every sub-order number are released, so a new order can use them immediately.
    Either way the request is one transaction: any error rolls everything back, never a half-deleted order."""
    if order.status == "removed" and not permanent:
        raise HTTPException(409, "This order is already removed")
    has_prod = _order_has_production(db, order.id)
    if order.status in OPEN_STATUSES and has_prod:
        raise HTTPException(409, "This order has production recorded and is still running. Cancel it first, then remove it.")
    comps = db.scalars(select(Component).join(Suborder).where(Suborder.order_id == order.id)).unique().all()
    for c in comps:
        inv.release_component_reservations(db, c.id, actor, f"Order {order.order_number} removed")
    number, oid, prev = order.order_number, order.id, order.status
    comp_ids = [c.id for c in comps]
    step_ids = list(db.scalars(select(ComponentProcess.id).where(ComponentProcess.component_id.in_(comp_ids or [-1]))))
    db.flush()
    counts = {"suborders": db.scalar(select(func.count()).select_from(Suborder).where(Suborder.order_id == oid)) or 0,
              "parts": len(comp_ids), "workflow_steps": len(step_ids)}
    blockers = _history_blockers(db, oid, comp_ids, step_ids)
    audit_detail = {"order_number": number, "previous_status": prev, "reason": reason, "had_production": has_prod, **counts}
    if permanent and not blockers:
        try:
            with db.begin_nested():     # savepoint inside the request transaction: a failure here undoes only the erase attempt
                db.execute(update(ExcelImportSession).where(ExcelImportSession.order_id == oid).values(order_id=None))
                db.execute(delete(Attachment).where(
                    ((Attachment.owner_type == "order") & (Attachment.owner_id == oid)) |
                    ((Attachment.owner_type == "component") & (Attachment.owner_id.in_(comp_ids or [-1]))) |
                    ((Attachment.owner_type == "component_process") & (Attachment.owner_id.in_(step_ids or [-1])))))
                db.expire_all()
                db.delete(db.get(Order, oid))
                db.flush()
            audit(db, actor, "order.delete", "order", oid, {**audit_detail, "deleted": True})
            emit(db, "order.deleted", {"order_id": oid}, permission="orders.read")
            return {"deleted": True, "archived": False, "order_number": number, "removed": counts}
        except (IntegrityError, InternalError) as e:   # something protected we did not foresee: keep the data, archive instead
            log.warning("order %s could not be erased (%s); archiving instead", oid, str(e.__cause__ or e)[:200])
            blockers = ["a database protection rule"]
            order = db.get(Order, oid)
    if prev == "removed":
        raise HTTPException(409, "This order has protected history and must stay in the Bin")
    order.previous_status = prev
    order.original_order_number = number
    order.order_number = f"{number[:28]}~removed-{oid}"
    order.status = "removed"
    order.removed_at = datetime.now(timezone.utc)
    order.removed_by = actor.id
    order.removed_reason = reason or ""
    # release the customer-facing sub-order numbers too (they are unique across the whole factory)
    for so in db.scalars(select(Suborder).where(Suborder.order_id == oid)):
        if so.original_suborder_number is None:
            so.original_suborder_number = so.suborder_number
            so.suborder_number = f"{so.suborder_number[:40]}~removed-{so.id}"
    db.flush()
    audit(db, actor, "order.remove", "order", oid, {**audit_detail, "deleted": False, "kept_because": blockers})
    emit(db, "order.deleted", {"order_id": oid}, permission="orders.read")
    return {"deleted": False, "archived": True, "order_number": number, "kept_because": blockers, "removed": counts}


def restore_order(db: Session, order: Order, actor: User) -> Order:
    if order.status != "removed":
        raise HTTPException(409, "Only a removed order can be restored")
    number = order.original_order_number or order.order_number
    if db.scalar(select(Order).where(Order.order_number == number, Order.id != order.id)):
        raise HTTPException(409, f"Another order already uses the number {number}; rename or remove that one first")
    subs = list(db.scalars(select(Suborder).where(Suborder.order_id == order.id)))
    for so in subs:
        if so.original_suborder_number and db.scalar(select(Suborder.id).where(
                Suborder.suborder_number == so.original_suborder_number, Suborder.id != so.id)):
            raise HTTPException(409, f"Sub-order number {so.original_suborder_number} is already used by another order; "
                                     "rename or remove that one first")
    for so in subs:
        if so.original_suborder_number:
            so.suborder_number, so.original_suborder_number = so.original_suborder_number, None
    order.order_number = number
    order.status = order.previous_status if order.previous_status in ("open", "in_progress", "completed", "cancelled") else "cancelled"
    order.removed_at = order.removed_by = None
    order.removed_reason = ""
    order.previous_status = order.original_order_number = None
    db.flush()
    audit(db, actor, "order.restore", "order", order.id, {"order_number": number, "status": order.status})
    emit(db, "order.updated", {"order_id": order.id}, permission="orders.read")
    return order


# ------------------------------------------------------------------------------------------------- departments
def delete_department(db: Session, dept: Department, actor: User) -> dict:
    """Employees and machines of the department are detached (they keep working, just without a department). If stock
    history names the department it cannot be erased: it is deactivated and hidden instead."""
    people = db.execute(update(Employee).where(Employee.department_id == dept.id).values(department_id=None)).rowcount or 0
    machines = db.execute(update(Machine).where(Machine.department_id == dept.id).values(department_id=None)).rowcount or 0
    did, name = dept.id, dept.name
    db.flush()
    try:
        with db.begin_nested():
            db.execute(delete(DepartmentProcess).where(DepartmentProcess.department_id == did))
            db.expire_all()
            db.delete(db.get(Department, did))
            db.flush()
        audit(db, actor, "department.delete", "department", did, {"name": name, "employees_detached": people, "machines_detached": machines})
        return {"deleted": True, "archived": False, "employees_detached": people, "machines_detached": machines}
    except (IntegrityError, DBAPIError):
        d = db.get(Department, did)
        d.is_active = False
        db.flush()
        audit(db, actor, "department.deactivate", "department", did, {"name": name, "reason": "history references it"})
        return {"deleted": False, "archived": True, "employees_detached": people, "machines_detached": machines,
                "message": "Kept as an inactive department because stock history refers to it; it no longer appears in lists."}


# ------------------------------------------------------------------------------------------------- machines
def delete_machine(db: Session, m: Machine, actor: User) -> dict:
    """Erase a machine nothing refers to; retire (hide) one that production history names."""
    mid, name = m.id, m.name
    used_steps = db.scalar(select(func.count()).select_from(ComponentProcess).where(ComponentProcess.machine_id == mid)) or 0
    if used_steps:
        db.execute(update(ComponentProcess).where(ComponentProcess.machine_id == mid, ComponentProcess.status.notin_(("completed", "cancelled")))
                   .values(machine_id=None))     # open tasks are no longer tied to a machine that is going away
    db.flush()
    try:
        with db.begin_nested():
            db.expire_all()
            db.delete(db.get(Machine, mid))
            db.flush()
        audit(db, actor, "machine.delete", "machine", mid, {"name": name})
        return {"deleted": True, "archived": False}
    except (IntegrityError, DBAPIError):
        mm = db.get(Machine, mid)
        mm.is_active = False
        mm.status = "idle"
        db.flush()
        audit(db, actor, "machine.retire", "machine", mid, {"name": name, "reason": "history references it"})
        return {"deleted": False, "archived": True,
                "message": "Retired: production history names this machine, so it is hidden instead of erased."}


# ------------------------------------------------------------------------------------------------- stock
def remove_stock_item(db: Session, item_id: int, actor: User, write_off: bool = False, note: str = "") -> dict:
    """Remove a stock item from every list.
    * Reserved stock blocks removal (release the reservation first).
    * Remaining quantity needs write_off=true; it is written off through the ledger (adjust_out) so totals stay truthful.
    * An item with no ledger rows at all is deleted for real; otherwise it is archived and revives if the same spec is added again."""
    item = db.scalar(select(InventoryItem).where(InventoryItem.id == item_id).with_for_update(of=InventoryItem))
    if not item:
        raise HTTPException(404, "Inventory item not found")
    if item.is_archived:
        raise HTTPException(409, "This stock item is already removed")
    if item.reserved_quantity > 0:
        raise HTTPException(409, f"{item.reserved_quantity} {item.unit} of this stock is reserved for orders. Release the reservation first.")
    name, qty = item.name, item.quantity
    if qty > 0:
        if not write_off:
            raise HTTPException(409, f"{qty} {item.unit} are still in stock. Confirm to write them off and remove the item.")
        inv.post_transaction(db, item.id, "adjust_out", qty, weight=item.weight_kg, user=actor, ref_type="stock_removal",
                             note=(note or "Stock item removed from the list"))
        db.refresh(item)
    has_ledger = db.scalar(select(func.count()).select_from(InventoryTransaction).where(InventoryTransaction.item_id == item_id)) or 0
    if not has_ledger:
        db.delete(item)
        db.flush()
        audit(db, actor, "inventory.delete", "inventory_item", item_id, {"name": name})
        return {"deleted": True, "archived": False, "written_off": str(qty)}
    item.is_archived = True
    item.archived_at = datetime.now(timezone.utc)
    db.flush()
    audit(db, actor, "inventory.archive", "inventory_item", item_id, {"name": name, "written_off": str(qty)})
    emit(db, "inventory.changed", {"item_id": item_id, "removed": True}, permission="inventory.read")
    return {"deleted": False, "archived": True, "written_off": str(qty)}


def revive_if_archived(item: InventoryItem | None) -> InventoryItem | None:
    if item is not None and item.is_archived:
        item.is_archived = False
        item.archived_at = None
    return item
