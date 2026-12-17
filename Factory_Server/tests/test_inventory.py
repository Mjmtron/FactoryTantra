import threading
from decimal import Decimal as D
import pytest
from fastapi import HTTPException
from sqlalchemy import text
from app.core.db import SessionLocal, engine
from app.services import inventory as inv


@pytest.fixture()
def sheet(client, H):
    """A 2500x1250x3mm SS304 sheet line with 10 sheets."""
    mat = client.post("/materials", headers=H["owner"], json={"name": "SS304", "grade": "304", "density_g_cm3": "8.0"}).json()
    cats = {c["name"]: c for c in client.get("/inventory-categories", headers=H["owner"]).json()}
    r = client.post("/inventory", headers=H["admin"], json={
        "category_id": cats["Sheets"]["id"], "name": "SS304 sheet", "material_id": mat["id"], "thickness_mm": "3",
        "length_mm": "2500", "width_mm": "1250", "unit": "sheet", "storage_location": "Rack A", "min_stock": "3",
        "opening_quantity": "10"})
    assert r.status_code == 201, r.text
    return r.json()


def op(client, H, item, kind, qty, who="admin", **kw):
    return client.post(f"/inventory/{item['id']}/transactions", headers=H[who],
                       json={"kind": kind, "quantity": str(qty), **kw})


def get(client, H, item):
    return client.get(f"/inventory/{item['id']}", headers=H["admin"]).json()


def test_opening_balance_goes_through_ledger_with_computed_weight(client, H, sheet):
    # 2500*1250*3 mm = 9375 cm3 * 8.0 g/cm3 = 75 kg per sheet -> 750 kg for 10 sheets
    assert D(str(sheet["quantity"])) == 10 and D(str(sheet["weight_kg"])) == D("750")
    hist = client.get(f"/inventory/{sheet['id']}/history", headers=H["admin"]).json()
    assert len(hist) == 1 and hist[0]["kind"] == "add" and hist[0]["note"] == "Opening balance"


def test_remove_updates_stock_and_ledger(client, H, sheet):
    r = op(client, H, sheet, "remove", 4)
    assert r.status_code == 201 and D(str(r.json()["qty_after"])) == 6
    cur = get(client, H, sheet)
    assert D(str(cur["quantity"])) == 6 and D(str(cur["weight_kg"])) == D("450")
    assert len(client.get(f"/inventory/{sheet['id']}/history", headers=H["admin"]).json()) == 2


def test_cannot_overdraw(client, H, sheet):
    assert op(client, H, sheet, "remove", 11).status_code == 409
    assert D(str(get(client, H, sheet)["quantity"])) == 10  # unchanged


def test_reserved_stock_is_protected(client, H, sheet):
    assert op(client, H, sheet, "reserve", 8).status_code == 201
    assert op(client, H, sheet, "remove", 3).status_code == 409  # only 2 available
    assert op(client, H, sheet, "remove", 2).status_code == 201
    assert op(client, H, sheet, "reserve", 1).status_code == 409
    assert op(client, H, sheet, "release", 9).status_code == 409  # only 8 reserved
    assert op(client, H, sheet, "release", 8).status_code == 201
    cur = get(client, H, sheet)
    assert D(str(cur["reserved_quantity"])) == 0 and D(str(cur["quantity"])) == 8


def test_damage_and_scrap_recorded_with_kind(client, H, sheet):
    assert op(client, H, sheet, "damage", 1, note="forklift").status_code == 201
    assert op(client, H, sheet, "scrap", 1).status_code == 201
    kinds = [t["kind"] for t in client.get(f"/inventory/{sheet['id']}/history", headers=H["admin"]).json()]
    assert kinds[:2] == ["scrap", "damage"]


def test_idempotent_replay_does_not_duplicate(client, H, sheet):
    a = op(client, H, sheet, "remove", 2, client_op_id="phone-1-op-77")
    b = op(client, H, sheet, "remove", 2, client_op_id="phone-1-op-77")
    assert a.json()["id"] == b.json()["id"]
    assert D(str(get(client, H, sheet)["quantity"])) == 8  # removed once, not twice


def test_quantity_cannot_be_patched_directly(client, H, sheet):
    r = client.patch(f"/inventory/{sheet['id']}", headers=H["admin"], json={"quantity": "999", "min_stock": "1"})
    assert r.status_code == 200
    cur = get(client, H, sheet)
    assert D(str(cur["quantity"])) == 10 and D(str(cur["min_stock"])) == 1  # min_stock changed, quantity ignored


def test_worker_and_supervisor_cannot_change_stock(client, H, sheet):
    assert op(client, H, sheet, "add", 5, who="worker").status_code == 403
    assert op(client, H, sheet, "add", 5, who="supervisor").status_code == 403
    assert client.get("/inventory", headers=H["supervisor"]).status_code == 200  # read is allowed
    assert client.get("/inventory", headers=H["worker"]).status_code == 403


def test_ledger_rows_cannot_be_tampered_with_at_database_level(client, H, sheet):
    with engine.connect() as c:
        with pytest.raises(Exception, match="append-only"):
            c.execute(text("UPDATE inventory_transactions SET qty_delta = 1000"))
        c.rollback()
        with pytest.raises(Exception, match="append-only"):
            c.execute(text("DELETE FROM inventory_transactions"))
        c.rollback()


def test_db_constraint_blocks_negative_stock_even_if_service_bypassed(client, H, sheet):
    with engine.connect() as c:
        with pytest.raises(Exception, match="ck_inv_qty_nonneg"):
            c.execute(text("UPDATE inventory_items SET quantity = -1"))
        c.rollback()


def test_low_stock_notification_fires_once_on_crossing(client, H, sheet, users):
    op(client, H, sheet, "remove", 6)   # 10 -> 4  (min 3): above threshold, no alert
    op(client, H, sheet, "remove", 1)   # 4 -> 3: crosses threshold -> alert
    op(client, H, sheet, "remove", 1)   # 3 -> 2: already below, no second alert
    with SessionLocal() as db:
        n = db.execute(text("select count(*) from notifications where kind='low_stock' and user_id=:u"),
                       {"u": users["owner"].id}).scalar()
    assert n == 1


def test_transfer_between_locations(client, H, sheet):
    r = client.post(f"/inventory/{sheet['id']}/transfer", headers=H["admin"],
                    json={"to_location": "Rack B", "quantity": "4"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert D(str(body["source"]["quantity"])) == 6 and D(str(body["destination"]["quantity"])) == 4
    assert body["destination"]["storage_location"] == "Rack B"
    assert D(str(body["destination"]["weight_kg"])) == D("300")
    # second transfer reuses the destination row instead of creating a duplicate
    r2 = client.post(f"/inventory/{sheet['id']}/transfer", headers=H["admin"],
                     json={"to_location": "Rack B", "quantity": "1"})
    assert r2.json()["destination"]["id"] == body["destination"]["id"]
    assert D(str(r2.json()["destination"]["quantity"])) == 5


def test_sheet_item_requires_dimensions(client, H):
    cats = {c["name"]: c for c in client.get("/inventory-categories", headers=H["owner"]).json()}
    r = client.post("/inventory", headers=H["admin"], json={"category_id": cats["Sheets"]["id"], "name": "bad"})
    assert r.status_code == 422


def test_non_sheet_category_and_custom_category(client, H):
    cats = {c["name"]: c for c in client.get("/inventory-categories", headers=H["owner"]).json()}
    r = client.post("/inventory", headers=H["admin"], json={
        "category_id": cats["Gas"]["id"], "name": "Oxygen cylinder", "unit": "cylinder", "min_stock": "2",
        "opening_quantity": "5"})
    assert r.status_code == 201
    c = client.post("/inventory-categories", headers=H["owner"], json={"name": "Paint"})
    assert c.status_code == 201
    assert client.post("/inventory-categories", headers=H["admin"], json={"name": "X"}).status_code == 403


def test_concurrent_removals_never_oversell(client, H, sheet):
    """20 simultaneous requests for 1 sheet each against 10 in stock: exactly 10 may succeed."""
    results, lock = [], threading.Lock()

    def worker(i):
        with SessionLocal() as db:
            try:
                inv.post_transaction(db, sheet["id"], "remove", 1, note=f"race{i}")
                db.commit()
                out = "ok"
            except HTTPException as e:
                db.rollback()
                out = e.status_code
        with lock:
            results.append(out)

    ts = [threading.Thread(target=worker, args=(i,)) for i in range(20)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert results.count("ok") == 10 and results.count(409) == 10
    cur = get(client, H, sheet)
    assert D(str(cur["quantity"])) == 0
    hist = client.get(f"/inventory/{sheet['id']}/history", headers=H["admin"]).json()
    assert len([h for h in hist if h["kind"] == "remove"]) == 10  # ledger agrees with stock
