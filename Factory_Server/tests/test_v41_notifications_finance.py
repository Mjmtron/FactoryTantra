"""v4.1: notifications (unread, bulk, filters, deleting never touches business records) and finance (transportation, variance, nothing assumed)."""
from sqlalchemy import select
from app.core.db import SessionLocal
from app.models import Notification, Order
from app.services.notify import notify_users
from tests.test_integration import setup_factory


def seed(users, n=5, who="employee"):
    with SessionLocal() as s:
        for i in range(n):
            notify_users(s, [users[who].id], "task_assigned" if i % 2 == 0 else "message", f"Title {i}", f"body about order {i}", {"order_id": 1})
        s.commit()
        return [x.id for x in s.scalars(select(Notification).where(Notification.user_id == users[who].id).order_by(Notification.id))]


def test_unread_filter_and_bulk_actions(client, H, users):
    ids = seed(users)
    E = H["employee"]
    assert len(client.get("/notifications", headers=E).json()) == 5
    assert client.post(f"/notifications/{ids[0]}/read", headers=E).status_code == 204
    assert len(client.get("/notifications", headers=E, params={"read": False}).json()) == 4
    assert len(client.get("/notifications", headers=E, params={"read": True}).json()) == 1
    assert client.post(f"/notifications/{ids[0]}/unread", headers=E).status_code == 204          # mark as unread
    assert len(client.get("/notifications", headers=E, params={"unread_only": True}).json()) == 5
    assert {n["kind"] for n in client.get("/notifications", headers=E, params={"kind": "message"}).json()} == {"message"}
    assert len(client.get("/notifications", headers=E, params={"q": "TITLE 3"}).json()) == 1       # case-insensitive text filter
    assert len(client.get("/notifications", headers=E, params={"q": "%"}).json()) == 0              # wildcard is literal
    r = client.post("/notifications/bulk", headers=E, json={"action": "read", "ids": ids[:3]})
    assert r.json() == {"action": "read", "changed": 3, "ignored": 0}
    assert len(client.get("/notifications", headers=E, params={"read": False}).json()) == 2
    assert client.post("/notifications/bulk", headers=E, json={"action": "unread", "ids": ids[:2]}).json()["changed"] == 2
    assert client.post("/notifications/bulk", headers=E, json={"action": "bogus", "ids": ids}).status_code == 422
    assert client.post("/notifications/bulk", headers=E, json={"action": "read", "ids": []}).status_code == 422


def test_bulk_delete_is_mine_only_and_never_touches_the_business_record(client, H, users):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=5)
    mine = seed(users, 4, "employee"); theirs = seed(users, 2, "admin")
    r = client.post("/notifications/bulk", headers=H["employee"], json={"action": "delete", "ids": mine[:2] + theirs})
    assert r.json() == {"action": "delete", "changed": 2, "ignored": 2}                                 # someone else's ids are ignored, not deleted
    assert len(client.get("/notifications", headers=H["employee"]).json()) == 2
    assert len(client.get("/notifications", headers=H["admin"]).json()) == 2                            # untouched
    with SessionLocal() as s:
        assert s.get(Order, F["order"]["id"]) is not None                                               # the order the notifications were about is still there
    assert client.delete(f"/notifications/{mine[2]}", headers=H["employee"]).status_code == 204
    assert client.post("/notifications/bulk", headers=H["employee"], json={"action": "read", "ids": [1]}).status_code == 200
    assert client.get("/notifications").status_code == 401


def test_finance_transportation_variance_and_nothing_assumed(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=5)
    oid = F["order"]["id"]; O = H["owner"]
    g = lambda: client.get(f"/owner/finance/orders/{oid}", headers=O).json()
    d = g()
    assert d["customer_price"] is None and d["actual_cost"] is None and d["variance_total"] is None and d["contribution_actual"] is None
    assert "customer price not entered" in d["missing"]                                                 # unknown stays unknown, never zero
    add = lambda kind, basis, amt: client.post(f"/owner/finance/orders/{oid}/costs", headers=O, json={"kind": kind, "basis": basis, "amount": amt})
    assert add("transportation", "estimate", 500).status_code == 201                                    # new cost kind
    assert add("bogus", "actual", 1).status_code == 422
    d = g()
    assert d["variance_total"] is None and d["variance_by_kind"] == {} and "No cost type has both" in d["variance_note"]
    add("transportation", "actual", 650); add("material", "actual", 4000); add("labour", "estimate", 900)
    client.put(f"/owner/finance/orders/{oid}/price", headers=O, json={"customer_price": 10000, "note": "PO 77"})
    d = g()
    assert d["variance_by_kind"] == {"transportation": 150.0}                                           # only where BOTH exist; material/labour not compared to nothing
    assert d["variance_total"] == 150.0                                                                 # NOT 4650-1400: material/labour have only one side
    assert d["actual_cost"] == 4650 and d["estimated_cost"] == 1400                                      # totals stay as entered
    assert d["contribution_actual"] == 5350 and d["margin_pct_actual"] == 53.5                          # existing formula unchanged
    entry = [e for e in d["entries"] if e["kind"] == "transportation" and e["basis"] == "actual"][0]
    assert client.post(f"/owner/finance/costs/{entry['id']}/void", headers=O, json={"reason": "wrong invoice"}).status_code == 200
    assert g()["actual_by_kind"].get("transportation") is None and any(e["voided"] for e in g()["entries"])   # voided stays visible, stops counting
    for role in ("admin", "employee"):
        assert client.get(f"/owner/finance/orders/{oid}", headers=H[role]).status_code == 403
        assert add_as(client, H[role], oid).status_code == 403


def add_as(client, h, oid):
    return client.post(f"/owner/finance/orders/{oid}/costs", headers=h, json={"kind": "other", "basis": "actual", "amount": 1})
