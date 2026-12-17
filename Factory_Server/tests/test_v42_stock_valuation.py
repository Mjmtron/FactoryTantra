"""V4.2 stock valuation: owner/finance only; quantity on hand x current unit price; unpriced items are never counted as zero."""
from decimal import Decimal
from sqlalchemy import select
from app.core.db import SessionLocal
from app.models import AuditLog
from tests.test_v41_inventory_sheets import mk_item, item


def val(client, H, who="owner", **p):
    return client.get("/inventory/valuation", headers=H[who], params=p)


def test_prices_are_owner_only_and_never_leak_into_normal_inventory_endpoints(client, H):
    it = mk_item(client, H, "Gas A", qty=10)
    assert client.put(f"/inventory/{it['id']}/price", headers=H["admin"], json={"unit_price": 5}).status_code == 403
    assert client.put(f"/inventory/{it['id']}/price", headers=H["employee"], json={"unit_price": 5}).status_code == 403
    assert val(client, H, "admin").status_code == 403 and val(client, H, "employee").status_code == 403
    assert client.put(f"/inventory/{it['id']}/price", headers=H["owner"], json={"unit_price": "12.5"}).status_code == 200
    for who in ("admin", "owner"):
        assert "unit_price" not in item(client, H, it["id"]) and "unit_price" not in client.get(f"/inventory/{it['id']}", headers=H[who]).json()


def test_valuation_math_unpriced_items_archived_and_validation(client, H):
    a, b, c = (mk_item(client, H, n, qty=q) for n, q in (("Val A", 10), ("Val B", 4), ("Val C", 7)))
    before = val(client, H).json()
    client.put(f"/inventory/{a['id']}/price", headers=H["owner"], json={"unit_price": "12.5"})
    client.put(f"/inventory/{b['id']}/price", headers=H["owner"], json={"unit_price": "0"})        # a real price of zero is a price
    v = val(client, H).json()
    rows = {r["name"]: r for r in v["rows"]}
    assert Decimal(rows["Val A"]["value"]) == Decimal("125.00") and Decimal(rows["Val B"]["value"]) == 0 and rows["Val C"]["value"] is None
    assert Decimal(v["total_value"]) - Decimal(before["total_value"]) == Decimal("125.00")                   # unpriced Val C is not counted as 0 ...
    assert v["unpriced_items"] - before["unpriced_items"] == -2                                              # A and B got prices, C stays unpriced
    cat = next(x for x in v["categories"] if x["category"] == rows["Val A"]["category"])
    assert cat["unpriced_items"] >= 1 and Decimal(cat["value"]) >= Decimal("125.00")
    assert v["method"].startswith("quantity on hand")
    # reserved stock is still owned; archived items drop out unless asked for
    assert client.delete(f"/inventory/{c['id']}", headers=H["admin"], params={"write_off": True, "note": "scrapped"}).status_code in (200, 204)
    names = {r["name"] for r in val(client, H).json()["rows"]}
    assert "Val C" not in names and "Val C" in {r["name"] for r in val(client, H, include_archived=True).json()["rows"]}
    # validation
    for bad in (-1, "abc"):
        assert client.put(f"/inventory/{a['id']}/price", headers=H["owner"], json={"unit_price": bad}).status_code == 422
    assert client.put("/inventory/999999/price", headers=H["owner"], json={"unit_price": 1}).status_code == 404
    r = client.put(f"/inventory/{a['id']}/price", headers=H["owner"], json={"unit_price": None})              # clearing makes it unpriced again
    assert r.status_code == 200 and r.json()["unit_price"] is None
    assert next(x for x in val(client, H).json()["rows"] if x["item_id"] == a["id"])["value"] is None


def test_bulk_prices_are_all_or_nothing_and_every_change_is_audited(client, H):
    a, b = mk_item(client, H, "Bulk A", qty=2), mk_item(client, H, "Bulk B", qty=3)
    r = client.put("/inventory/prices", headers=H["owner"], json={"prices": [{"item_id": a["id"], "unit_price": 10}, {"item_id": 999999, "unit_price": 1}]})
    assert r.status_code == 422
    assert next(x for x in val(client, H).json()["rows"] if x["item_id"] == a["id"])["unit_price"] is None            # nothing was applied
    assert client.put("/inventory/prices", headers=H["owner"], json={"prices": [{"item_id": a["id"], "unit_price": 1}, {"item_id": a["id"], "unit_price": 2}]}).status_code == 422
    r = client.put("/inventory/prices", headers=H["owner"], json={"prices": [{"item_id": a["id"], "unit_price": 10}, {"item_id": b["id"], "unit_price": "2.5"}], "note": "Nov quotes"})
    assert r.status_code == 200 and r.json() == {"changed": 2, "unchanged": 0}
    again = client.put("/inventory/prices", headers=H["owner"], json={"prices": [{"item_id": a["id"], "unit_price": 10}]})
    assert again.json() == {"changed": 0, "unchanged": 1}                                                             # same price: no audit noise
    with SessionLocal() as s:
        rows = list(s.scalars(select(AuditLog).where(AuditLog.action == "inventory.price_set", AuditLog.entity_id.in_([str(a["id"]), str(b["id"])]))))
    assert len(rows) == 2 and all(x.detail.get("note") == "Nov quotes" and x.detail.get("bulk") for x in rows)
    assert client.put("/inventory/prices", headers=H["admin"], json={"prices": [{"item_id": a["id"], "unit_price": 1}]}).status_code == 403
