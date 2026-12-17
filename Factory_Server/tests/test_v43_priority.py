"""v4.3 priority: new work is LOWEST (4); the employee list is ordered by priority first, deadline only breaks ties."""
from datetime import date, timedelta
from tests.test_integration import mk_worker, setup_factory
from tests.test_production import assign


def mk_order(client, H, comp_id, number, prio=None, days=10, parts=1):
    body = {"order_number": number, "company_id": comp_id, "expected_delivery": str(date.today() + timedelta(days=days))}
    if prio is not None:
        body["priority"] = prio
    o = client.post("/orders", headers=H["owner"], json=body).json()
    sub = client.post(f"/orders/{o['id']}/suborders", headers=H["owner"], json={"suborder_number": number + "-A"}).json()
    return o, sub


def test_new_order_suborder_and_part_default_to_lowest(client, H):
    F = setup_factory(client, H, n_components=1)
    o, sub = mk_order(client, H, F["company"]["id"], "3001")
    assert o["priority"] == 4 and sub["priority"] == 4
    c = client.post(f"/suborders/{sub['id']}/components", headers=H["owner"], json={
        "name": "P", "drawing_number": "D1", "material_id": F["mat"]["id"], "thickness_mm": "3",
        "length_mm": "1", "width_mm": "1", "required_qty": 1}).json()
    assert c["priority"] == 4
    assert client.post("/orders", headers=H["owner"], json={"order_number": "3002", "company_id": F["company"]["id"], "priority": 5}).status_code == 422


def test_my_tasks_sorted_by_priority_not_by_delivery(client, H):
    F = setup_factory(client, H, n_components=1)
    uid, wh = mk_worker(client, H, "ravi")
    want = {}
    # nearest deadline has the LOWEST priority; furthest deadline is URGENT -> urgent must still come first
    for number, prio, days in (("4001", 4, 2), ("4002", 2, 20), ("4003", 1, 30), ("4004", 3, 5)):
        o, sub = mk_order(client, H, F["company"]["id"], number, prio, days)
        c = client.post(f"/suborders/{sub['id']}/components", headers=H["owner"], json={
            "name": "P" + number, "drawing_number": "D" + number, "material_id": F["mat"]["id"], "thickness_mm": "3",
            "length_mm": "1", "width_mm": "1", "required_qty": 1, "priority": prio}).json()
        st = [s for s in client.get(f"/components/{c['id']}", headers=H["owner"]).json()["steps"] if s["process"] == "Designing"][0]
        assign(client, H, st["id"], uid)
        want[number] = prio
    rows = client.get("/tasks/mine", headers=wh).json()
    got = [r["order_number"] for r in rows if r["stage"] == "Designing"]
    assert got == ["4003", "4002", "4004", "4001"]                       # 1, 2, 3, 4
    assert client.get("/tasks/mine", headers=wh).json() == rows          # stable across refreshes


def test_deadline_breaks_ties_inside_one_priority(client, H):
    F = setup_factory(client, H, n_components=1)
    uid, wh = mk_worker(client, H, "sita")
    for number, days in (("5001", 20), ("5002", 3), ("5003", 9)):
        o, sub = mk_order(client, H, F["company"]["id"], number, 2, days)
        c = client.post(f"/suborders/{sub['id']}/components", headers=H["owner"], json={
            "name": "P", "drawing_number": "D" + number, "material_id": F["mat"]["id"], "thickness_mm": "3",
            "length_mm": "1", "width_mm": "1", "required_qty": 1, "priority": 2}).json()
        st = [s for s in client.get(f"/components/{c['id']}", headers=H["owner"]).json()["steps"] if s["process"] == "Designing"][0]
        assign(client, H, st["id"], uid)
    got = [r["order_number"] for r in client.get("/tasks/mine", headers=wh).json() if r["stage"] == "Designing"]
    assert got == ["5002", "5003", "5001"]
