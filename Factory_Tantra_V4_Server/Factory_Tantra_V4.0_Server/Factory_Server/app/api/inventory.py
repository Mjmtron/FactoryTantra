from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import require
from app.core.db import get_db
from app.models import InventoryCategory, InventoryItem, InventoryTransaction, Material, User
from app.schemas.core import InventoryItemIn, InventoryItemPatch, StockOpIn, TransferIn
from app.services import inventory as inv
from app.services.audit import audit
from app.services.removal import remove_stock_item, revive_if_archived

router = APIRouter(prefix="/inventory", tags=["inventory"])


def item_out(i: InventoryItem) -> dict:
    return {"id": i.id, "category_id": i.category_id, "category": i.category.name, "name": i.name,
            "material_id": i.material_id, "material": i.material.name if i.material else None,
            "thickness_mm": i.thickness_mm, "length_mm": i.length_mm, "width_mm": i.width_mm,
            "quantity": i.quantity, "weight_kg": i.weight_kg, "reserved_quantity": i.reserved_quantity,
            "available_quantity": i.available_quantity, "unit": i.unit, "storage_location": i.storage_location,
            "min_stock": i.min_stock, "low_stock": i.min_stock > 0 and i.available_quantity <= i.min_stock}


def tx_out(t: InventoryTransaction) -> dict:
    return {"id": t.id, "item_id": t.item_id, "kind": t.kind, "qty_delta": t.qty_delta,
            "weight_delta_kg": t.weight_delta_kg, "reserved_delta": t.reserved_delta, "qty_after": t.qty_after,
            "reserved_after": t.reserved_after, "user_id": t.user_id, "reference_type": t.reference_type,
            "reference_id": t.reference_id, "note": t.note, "created_at": t.created_at}


@router.get("")
def list_items(category_id: int | None = None, material_id: int | None = None, low_stock: bool | None = None,
               db: Session = Depends(get_db, scope="function"), _=Depends(require("inventory.read"))):
    q = select(InventoryItem).where(InventoryItem.is_archived.is_(False)).order_by(InventoryItem.name, InventoryItem.thickness_mm)
    if category_id:
        q = q.where(InventoryItem.category_id == category_id)
    if material_id:
        q = q.where(InventoryItem.material_id == material_id)
    items = [item_out(i) for i in db.scalars(q).unique()]
    if low_stock is not None:
        items = [i for i in items if i["low_stock"] == low_stock]
    return items


@router.get("/shortages")
def shortages(db: Session = Depends(get_db, scope="function"), _=Depends(require("inventory.read"))):
    return [i for i in (item_out(x) for x in db.scalars(select(InventoryItem).where(InventoryItem.is_archived.is_(False))).unique()) if i["low_stock"]]


@router.post("", status_code=201)
def create_item(body: InventoryItemIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("inventory.write"))):
    cat = db.get(InventoryCategory, body.category_id)
    if not cat:
        raise HTTPException(422, "Category not found")
    if body.material_id and not db.get(Material, body.material_id):
        raise HTTPException(422, "Material not found")
    if cat.tracks_sheets and not (body.material_id and body.thickness_mm and body.length_mm and body.width_mm):
        raise HTTPException(422, "Sheet items need material, thickness, length and width")
    dup = db.scalar(select(InventoryItem).where(
        InventoryItem.category_id == body.category_id, InventoryItem.name == body.name,
        InventoryItem.material_id.is_not_distinct_from(body.material_id),
        InventoryItem.thickness_mm.is_not_distinct_from(body.thickness_mm),
        InventoryItem.length_mm.is_not_distinct_from(body.length_mm),
        InventoryItem.width_mm.is_not_distinct_from(body.width_mm),
        InventoryItem.storage_location == body.storage_location))
    if dup and not dup.is_archived:
        raise HTTPException(409, "An identical inventory item already exists at that location")
    data = body.model_dump(exclude_unset=False, exclude={"opening_quantity", "opening_weight_kg"})
    if dup:       # a removed (archived) item of the same spec: bring it back instead of colliding with its unique identity
        item = revive_if_archived(dup)
        for k in ("unit", "min_stock"):
            if k in data:
                setattr(item, k, data[k])
    else:
        item = InventoryItem(**data, quantity=0, weight_kg=0, reserved_quantity=0)
        db.add(item)
    db.flush()
    if body.opening_quantity > 0:  # opening balance goes through the ledger like everything else
        inv.post_transaction(db, item.id, "add", body.opening_quantity, weight=body.opening_weight_kg, user=u,
                             note="Opening balance")
    audit(db, u, "inventory.create", "inventory_item", item.id)
    db.refresh(item)
    return item_out(item)


@router.get("/{item_id}")
def get_item(item_id: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("inventory.read"))):
    i = db.get(InventoryItem, item_id)
    if not i:
        raise HTTPException(404, "Inventory item not found")
    return item_out(i)


@router.patch("/{item_id}")
def patch_item(item_id: int, body: InventoryItemPatch, db: Session = Depends(get_db, scope="function"),
               u: User = Depends(require("inventory.write"))):
    i = db.get(InventoryItem, item_id)
    if not i:
        raise HTTPException(404, "Inventory item not found")
    d = body.model_dump(exclude_unset=True)
    for k, v in d.items():
        setattr(i, k, v)
    audit(db, u, "inventory.update", "inventory_item", i.id, {k: str(v) for k, v in d.items()})
    return item_out(i)


@router.delete("/{item_id}")
def delete_item(item_id: int, write_off: bool = False, note: str = "", db: Session = Depends(get_db, scope="function"),
                u: User = Depends(require("inventory.write"))):
    """Remove a stock item from the lists. Remaining stock must be confirmed with write_off=true (it is written off through the
    ledger). Reserved stock blocks removal. Items with history are archived (kept for reports), others are erased."""
    return remove_stock_item(db, item_id, u, write_off=write_off, note=note)


@router.post("/{item_id}/transactions", status_code=201)
def post_tx(item_id: int, body: StockOpIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("inventory.write"))):
    tx = inv.post_transaction(db, item_id, body.kind, body.quantity, weight=body.weight_kg, user=u,
                              note=body.note, client_op_id=body.client_op_id)
    db.refresh(tx)
    return tx_out(tx)


@router.post("/{item_id}/transfer", status_code=201)
def transfer(item_id: int, body: TransferIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("inventory.write"))):
    src, dest = inv.transfer(db, item_id, body.to_location, body.quantity, u, body.note, body.client_op_id)
    return {"source": item_out(src), "destination": item_out(dest)}


@router.get("/{item_id}/history")
def history(item_id: int, limit: int = 200, db: Session = Depends(get_db, scope="function"), _=Depends(require("inventory.read"))):
    if not db.get(InventoryItem, item_id):
        raise HTTPException(404, "Inventory item not found")
    rows = db.scalars(select(InventoryTransaction).where(InventoryTransaction.item_id == item_id)
                      .order_by(InventoryTransaction.id.desc()).limit(min(limit, 1000)))
    return [tx_out(t) for t in rows]
