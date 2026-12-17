"""v4.1 inventory + sheet management: persisted transactions, ledger-based adjustments (never overwrite), used/reserved/remaining, history."""
from decimal import Decimal
from tests.test_integration import setup_factory


def cat_id(client, H, name="Consumables"):
    cats = client.get("/inventory-categories", headers=H["admin"]).json()
    return [c for c in cats if c["name"] == name][0]["id"] if any(c["name"] == name for c in cats) else client.post(
        "/inventory-categories", headers=H["admin"], json={"name": name, "tracks_sheets": False}).json()["id"]


def mk_item(client, H, name="Cutting gas", qty=20, minimum=5, unit="cylinder"):
    r = client.post("/inventory", headers=H["admin"], json={"category_id": cat_id(client, H), "name": name, "unit": unit,
                                                           "storage_location": "Gas bay", "min_stock": minimum, "opening_quantity": qty})
    assert r.status_code == 201, r.text
    return r.json()


def item(client, H, iid):
    return [i for i in client.get("/inventory", headers=H["admin"]).json() if i["id"] == iid][0]


def test_general_item_adjustment_is_a_ledger_row_with_a_reason(client, H):
    it = mk_item(client, H)
    iid = it["id"]
    assert float(item(client, H, iid)["quantity"]) == 20
    r = client.post(f"/inventory/{iid}/adjust", headers=H["admin"], json={"new_quantity": 17, "reason": "stock count Nov"})
    assert r.status_code == 201 and float(r.json()["delta"]) == -3 and float(r.json()["qty_after"]) == 17
    assert client.post(f"/inventory/{iid}/adjust", headers=H["admin"], json={"delta": 4, "reason": "found behind rack"}).status_code == 201
    assert float(item(client, H, iid)["quantity"]) == 21
    kinds = [(t["kind"], float(t["qty_delta"]), t["note"]) for t in client.get(f"/inventory/{iid}/history", headers=H["admin"]).json()]
    assert ("adjust_out", -3.0, "stock count Nov") in kinds and ("adjust_in", 4.0, "found behind rack") in kinds     # history keeps both, nothing overwritten
    assert len(kinds) == 3                                                                                         # opening + 2 adjustments
    for bad in ({"reason": "no values"}, {"delta": 1, "new_quantity": 2, "reason": "both"}, {"delta": 1, "reason": "x"}, {"new_quantity": 21, "reason": "same value"}):
        assert client.post(f"/inventory/{iid}/adjust", headers=H["admin"], json=bad).status_code == 422, bad
    assert client.post(f"/inventory/{iid}/adjust", headers=H["admin"], json={"new_quantity": -1, "reason": "negative"}).status_code == 422
    assert client.post(f"/inventory/{iid}/adjust", headers=H["employee"], json={"delta": 1, "reason": "sneaky"}).status_code == 403
    assert client.post("/inventory/999999/adjust", headers=H["admin"], json={"delta": 1, "reason": "no such item"}).status_code == 404
    # cannot take more than is there
    assert client.post(f"/inventory/{iid}/adjust", headers=H["admin"], json={"delta": -500, "reason": "too much"}).status_code in (409, 422)
    assert float(item(client, H, iid)["quantity"]) == 21                                                          # a refused change changes nothing


def test_transactions_persist_and_low_stock_alerts(client, H):
    iid = mk_item(client, H, "Welding wire", qty=10, minimum=8, unit="kg")["id"]
    assert item(client, H, iid)["low_stock"] is False
    assert client.post(f"/inventory/{iid}/transactions", headers=H["admin"], json={"kind": "consume", "quantity": 4, "note": "job 12"}).status_code == 201
    assert float(item(client, H, iid)["quantity"]) == 6 and item(client, H, iid)["low_stock"] is True
    assert iid in [i["id"] for i in client.get("/inventory/shortages", headers=H["admin"]).json()]
    assert iid in [i["id"] for i in client.get("/inventory", headers=H["admin"], params={"low_stock": True}).json()]
    assert client.post(f"/inventory/{iid}/transactions", headers=H["admin"], json={"kind": "add", "quantity": 20, "note": "delivery"}).status_code == 201
    assert float(item(client, H, iid)["quantity"]) == 26 and item(client, H, iid)["low_stock"] is False
    assert client.post(f"/inventory/{iid}/transactions", headers=H["admin"], json={"kind": "consume", "quantity": 999}).status_code in (409, 422)   # no negative stock
    notes = [t["note"] for t in client.get(f"/inventory/{iid}/history", headers=H["admin"]).json()]
    assert "job 12" in notes and "delivery" in notes
    assert client.patch(f"/inventory/{iid}", headers=H["admin"], json={"min_stock": 3, "name": "Welding wire 1.2mm"}).status_code == 200
    assert item(client, H, iid)["name"] == "Welding wire 1.2mm" and float(item(client, H, iid)["quantity"]) == 26            # edit never touches the balance
    assert client.patch(f"/inventory/{iid}", headers=H["admin"], json={"quantity": 1000}).status_code in (200, 422)
    assert float(item(client, H, iid)["quantity"]) == 26                                                                    # quantity is not patchable


def test_sheet_stock_issue_return_adjust_with_used_reserved_remaining(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    specs = client.get("/sheet-inventory/specs", headers=H["admin"]).json()
    ss = [m for f in specs["families"] if f["family"].lower().startswith("ss") for m in f["grades"]][0]
    mid, th = ss["material_id"], ss["thicknesses_mm"][0]
    std = [s for s in specs["sheet_sizes"] if s["is_standard"]]
    assert len(std) >= 2                                                                                                     # 4x8 ft and 5x10 ft are offered
    r = client.post("/sheet-inventory/stock", headers=H["admin"], json={"material_id": mid, "thickness_mm": th, "sheet_size_id": std[0]["id"],
                                                                        "quantity": 30, "location": "Rack A", "supplier": "Steel Co", "purchase_reference": "PO-9", "min_stock": 5})
    assert r.status_code == 201, r.text
    iid = r.json()["item"]["item_id"]
    dept = client.get("/departments", headers=H["admin"]).json()
    did = dept[0]["id"] if dept else client.post("/departments", headers=H["admin"], json={"name": "Laser Bay"}).json()["id"]
    assert client.post("/sheet-inventory/issue", headers=H["admin"], json={"item_id": iid, "quantity": 8, "department_id": did, "purpose": "Order 55 cutting"}).status_code == 201
    assert client.post("/sheet-inventory/return", headers=H["admin"], json={"item_id": iid, "quantity": 3, "department_id": did}).status_code == 201
    assert client.post("/sheet-inventory/return", headers=H["admin"], json={"item_id": iid, "quantity": 50, "department_id": did}).status_code == 409   # more than issued
    assert client.post("/sheet-inventory/issue", headers=H["admin"], json={"item_id": iid, "quantity": 500, "department_id": did, "purpose": "too many"}).status_code in (409, 422)
    assert client.post(f"/sheet-inventory/{iid}/adjust", headers=H["admin"], json={"delta": -1, "reason": "one sheet damaged in rack"}).status_code == 201
    groups = client.get("/sheet-inventory", headers=H["admin"]).json()["groups"]
    row = [x for g in groups for x in g["items"] if x["item_id"] == iid][0]
    assert (float(row["quantity"]), float(row["used_quantity"]), float(row["available_quantity"])) == (30 - 8 + 3 - 1, 8 - 3, 30 - 8 + 3 - 1)   # remaining 24, used 5 (net of the return)
    assert row["storage_location"] == "Rack A" and row["length_mm"] and row["width_mm"] and row["thickness_mm"]
    assert "reserved_quantity" in row and "size_name" in row
    tot = [g for g in groups if any(x["item_id"] == iid for x in g["items"])][0]["totals"]
    assert float(tot["used_quantity"]) >= 5
    hist = client.get(f"/inventory/{iid}/history", headers=H["admin"]).json()
    assert {t["kind"] for t in hist} >= {"receipt", "issue", "return", "adjust_out"}                                        # every movement is on record
    assert client.post("/sheet-inventory/stock", headers=H["employee"], json={"material_id": mid, "thickness_mm": th, "quantity": 1}).status_code == 403
    assert client.post("/sheet-inventory/issue", headers=H["employee"], json={"item_id": iid, "quantity": 1, "department_id": did, "purpose": "no way"}).status_code == 403
