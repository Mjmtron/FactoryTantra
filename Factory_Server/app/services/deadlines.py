"""Deadline scan: notify admins about orders due within 2 days or already overdue (once per order per kind)."""
from datetime import date, timedelta
from sqlalchemy import select
from app.core.db import SessionLocal
from app.models import Notification, Order
from app.services.notify import notify_permission


def deadline_scan(today: date | None = None) -> dict:
    today = today or date.today()
    out = {"approaching": 0, "delayed": 0}
    with SessionLocal() as db:
        orders = db.scalars(select(Order).where(Order.status.in_(["open", "in_progress"]),
                                                Order.expected_delivery.is_not(None))).unique().all()
        for o in orders:
            kind = "order_delayed" if o.expected_delivery < today else \
                "deadline_near" if o.expected_delivery <= today + timedelta(days=2) else None
            if not kind:
                continue
            already = db.scalar(select(Notification.id).where(
                Notification.kind == kind, Notification.payload["order_id"].astext == str(o.id)).limit(1))
            if already:
                continue
            title = f"Order {o.order_number} is overdue" if kind == "order_delayed" else \
                f"Order {o.order_number} due {o.expected_delivery}"
            notify_permission(db, "orders.write", kind, title, o.company.name, {"order_id": o.id})
            out["delayed" if kind == "order_delayed" else "approaching"] += 1
        db.commit()
    return out
