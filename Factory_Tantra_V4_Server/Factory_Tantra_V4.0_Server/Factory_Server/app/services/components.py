"""Shared rules for changing existing components / orders (used by the PATCH endpoints and the Excel bulk update)."""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Component, ComponentProcess, Order, Suborder
from app.services.notify import notify_permission, notify_users
from app.services.production import compute_status, recompute_component, recompute_order_status


def min_allowed_qty(comp: Component) -> int:
    """A component's quantity cannot drop below what production already accounts for."""
    return max([s.completed_qty + s.written_off_qty for s in comp.steps], default=0)


def apply_component_changes(db: Session, comp: Component, d: dict) -> None:
    """d holds model field names -> new values (already validated for type). Raises 409 if production blocks it."""
    if "required_qty" in d:
        most = min_allowed_qty(comp)
        if d["required_qty"] < most:
            raise HTTPException(409, f"Cannot reduce below {most}: production already recorded")
        for s in comp.steps:
            if s.status == "cancelled":
                continue  # cancelled tasks keep their state
            s.required_qty = d["required_qty"]
            s.status = compute_status(s)  # keeps on_hold/blocked, re-derives everything else
            if s.status != "completed":
                s.completed_at = None
    for k, v in d.items():
        setattr(comp, k, v)
    recompute_component(db, comp)
    recompute_order_status(db, comp.suborder.order)


def notify_delivery_changed(db: Session, order: Order, old_date) -> None:
    worker_ids = db.scalars(select(ComponentProcess.assigned_user_id).join(Component).join(Suborder)
                            .where(Suborder.order_id == order.id, ComponentProcess.assigned_user_id.is_not(None))).all()
    notify_users(db, set(worker_ids), "delivery_changed", f"Delivery date changed: {order.order_number}",
                 f"New date: {order.expected_delivery}", {"order_id": order.id})
    notify_permission(db, "tasks.assign", "delivery_changed", f"Delivery date changed: {order.order_number}",
                      f"{old_date} -> {order.expected_delivery}", {"order_id": order.id})
