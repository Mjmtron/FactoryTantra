"""v3.0 Owner/Admin console API: one set of endpoints used by the desktop browser console (and available to the mobile
Owner Mode). Read-only analytics need `dashboard.owner`; money needs the owner-only `finance.*` permissions."""
import csv
import io
from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import require
from app.core.db import get_db
from app.models import AuditLog, Order, OrderCost, OrderFinancial, User
from app.models.finance import COST_KINDS
from app.services import owner_analytics as oa
from app.services.audit import audit

router = APIRouter(prefix="/owner", tags=["owner"])
D = "dashboard.owner"


def _days(d: int) -> int:
    return max(1, min(d, 365))


@router.get("/overview")
def overview(days: int = 30, db: Session = Depends(get_db, scope="function"), _=Depends(require(D))):
    return oa.overview(db, _days(days))


@router.get("/bottlenecks")
def bottlenecks(days: int = 30, db: Session = Depends(get_db, scope="function"), _=Depends(require(D))):
    return oa.bottlenecks(db, _days(days))


@router.get("/delay-risk")
def delay_risk(days: int = 30, db: Session = Depends(get_db, scope="function"), _=Depends(require(D))):
    return oa.delay_risk(db, _days(days))


@router.get("/capacity")
def capacity(horizon_days: int = 14, days: int = 30, db: Session = Depends(get_db, scope="function"), _=Depends(require(D))):
    return oa.capacity(db, max(1, min(horizon_days, 90)), _days(days))


@router.get("/quality")
def quality(days: int = 30, db: Session = Depends(get_db, scope="function"), _=Depends(require(D))):
    return oa.quality(db, _days(days))


@router.get("/utilisation")
def utilisation(days: int = 30, db: Session = Depends(get_db, scope="function"), _=Depends(require(D))):
    return oa.utilisation(db, _days(days))


@router.get("/inventory")
def inventory(days: int = 30, db: Session = Depends(get_db, scope="function"), _=Depends(require(D))):
    return oa.inventory_intel(db, _days(days))


@router.get("/delivery")
def delivery(days: int = 180, db: Session = Depends(get_db, scope="function"), _=Depends(require(D))):
    return oa.delivery_performance(db, _days(days))


# ------------------------------------------------------------------ finance (owner only)
@router.get("/finance/profitability")
def profitability(db: Session = Depends(get_db, scope="function"), _=Depends(require("finance.read"))):
    return oa.profitability(db)


@router.get("/finance/revenue-expenses")
def revenue_expenses(db: Session = Depends(get_db, scope="function"), _=Depends(require("finance.read"))):
    return oa.revenue_expenses(db)


@router.get("/finance/orders/{oid}")
def order_finance(oid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("finance.read"))):
    o = db.get(Order, oid)
    if not o:
        raise HTTPException(404, "Order not found")
    entries = db.scalars(select(OrderCost).where(OrderCost.order_id == oid).order_by(OrderCost.id)).all()
    return {**oa.order_profit(db, o), "entries": [{"id": c.id, "kind": c.kind, "basis": c.basis, "amount": float(c.amount),
            "incurred_on": c.incurred_on, "note": c.note, "voided": c.voided_at is not None, "void_reason": c.void_reason} for c in entries]}


class PriceIn(BaseModel):
    customer_price: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    note: str = Field(default="", max_length=200)


@router.put("/finance/orders/{oid}/price")
def set_price(oid: int, body: PriceIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("finance.write"))):
    o = db.get(Order, oid)
    if not o:
        raise HTTPException(404, "Order not found")
    f = db.get(OrderFinancial, oid)
    old = float(f.customer_price) if f and f.customer_price is not None else None
    if not f:
        f = OrderFinancial(order_id=oid)
        db.add(f)
    f.customer_price, f.price_note, f.updated_by = body.customer_price, body.note, u.id
    audit(db, u, "finance.price", "order", oid, {"old": old, "new": float(body.customer_price) if body.customer_price is not None else None})
    db.flush()
    return oa.order_profit(db, o)


class CostIn(BaseModel):
    kind: str
    basis: str
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    incurred_on: date | None = None
    note: str = Field(default="", max_length=300)


@router.post("/finance/orders/{oid}/costs", status_code=201)
def add_cost(oid: int, body: CostIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("finance.write"))):
    if db.get(Order, oid) is None:
        raise HTTPException(404, "Order not found")
    if body.kind not in COST_KINDS:
        raise HTTPException(422, f"kind must be one of {list(COST_KINDS)}")
    if body.basis not in ("actual", "estimate"):
        raise HTTPException(422, "basis must be 'actual' or 'estimate'")
    c = OrderCost(order_id=oid, kind=body.kind, basis=body.basis, amount=body.amount, incurred_on=body.incurred_on or date.today(),
                  note=body.note, created_by=u.id)
    db.add(c)
    db.flush()
    audit(db, u, "finance.cost_add", "order", oid, {"id": c.id, "kind": c.kind, "basis": c.basis, "amount": float(c.amount)})
    return {"id": c.id}


class VoidIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


@router.post("/finance/costs/{cid}/void")
def void_cost(cid: int, body: VoidIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("finance.write"))):
    """Entries are never edited or deleted: a wrong one is voided with a reason and stays visible in the history."""
    from datetime import datetime, timezone
    c = db.get(OrderCost, cid)
    if not c:
        raise HTTPException(404, "Cost entry not found")
    if c.voided_at:
        raise HTTPException(409, "Already voided")
    c.voided_at, c.voided_by, c.void_reason = datetime.now(timezone.utc), u.id, body.reason
    audit(db, u, "finance.cost_void", "order", c.order_id, {"id": c.id, "reason": body.reason})
    return {"id": c.id, "voided": True}


# ------------------------------------------------------------------ CSV export
def _cell(v):
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s       # spreadsheet formula-injection guard


def _csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    if rows:
        cols = list(rows[0].keys())
        w = csv.writer(buf)
        w.writerow(cols)
        for r in rows:
            w.writerow([_cell(r.get(c)) for c in cols])
    return buf.getvalue()


EXPORTS = {
    "delay-risk": (D, lambda db, d: [{**{k: v for k, v in o.items() if k != "current_departments"}, "current_departments": ", ".join(o["current_departments"])}
                                      for o in oa.delay_risk(db, d)["orders"]]),
    "bottlenecks": (D, lambda db, d: oa.bottlenecks(db, d)["processes"]),
    "capacity": (D, lambda db, d: oa.capacity(db, 14, d)["departments"]),
    "quality-departments": (D, lambda db, d: oa.quality(db, d)["by_department"]),
    "utilisation-employees": (D, lambda db, d: oa.utilisation(db, d)["employees"]),
    "utilisation-machines": (D, lambda db, d: oa.utilisation(db, d)["machines"]),
    "inventory-below-minimum": (D, lambda db, d: oa.inventory_intel(db, d)["below_minimum"]),
    "profitability": ("finance.read", lambda db, d: [{k: v for k, v in r.items() if not isinstance(v, (dict, list))} | {"missing": "; ".join(r["missing"])}
                                                     for r in oa.profitability(db)["orders"]]),
    "revenue-expenses": ("finance.read", lambda db, d: oa.revenue_expenses(db)["months"]),
}


@router.get("/export/{kind}.csv")
def export(kind: str, days: int = 30, db: Session = Depends(get_db, scope="function"), u: User = Depends(require(D))):
    if kind not in EXPORTS:
        raise HTTPException(404, f"Unknown export. Available: {sorted(EXPORTS)}")
    perm, fn = EXPORTS[kind]
    from app.api.deps import perms_of
    if perm not in perms_of(u):
        raise HTTPException(403, f"Missing permission: {perm}")
    data = _csv(fn(db, _days(days)))
    audit(db, u, "owner.export", "report", kind, {"days": days})
    return Response(data, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="tantra_{kind}_{date.today()}.csv"'})


# ------------------------------------------------------------------ security monitoring
@router.get("/security/login-failures")
def login_failures(hours: int = 24, db: Session = Depends(get_db, scope="function"), _=Depends(require("audit.read"))):
    from collections import Counter
    from datetime import datetime, timedelta, timezone
    since = datetime.now(timezone.utc) - timedelta(hours=max(1, min(hours, 24 * 30)))
    rows = db.scalars(select(AuditLog).where(AuditLog.action == "login_failed", AuditLog.created_at >= since).order_by(AuditLog.id.desc())).all()
    by_ip, by_user = Counter(), Counter()
    for r in rows:
        by_ip[r.detail.get("ip", "?")] += 1
        by_user[r.detail.get("username", "?")] += 1
    return {"window_hours": hours, "failures": len(rows), "by_ip": by_ip.most_common(10), "by_username": by_user.most_common(10),
            "recent": [{"at": r.created_at, "username": r.detail.get("username"), "ip": r.detail.get("ip"), "reason": r.detail.get("reason")} for r in rows[:50]],
            "suspicious": [ip for ip, n in by_ip.items() if n >= 10]}
