"""End-to-end factory scenario (spec section 20): Company X -> Order 1001 -> Suborder A -> 10 components ->
stock check/reservation -> every stage done by a different worker -> inventory ledger stays consistent."""
from datetime import date, timedelta
from decimal import Decimal as D
from sqlalchemy import text
from app.core.db import engine
from tests.conftest import login
import pytest as _pytest_legacy
pytestmark = _pytest_legacy.mark.usefixtures("legacy_xp")   # these tests verify the per-piece XP modes

STAGE_WORKERS = {"Designing": "designer", "Nesting": "nester", "Programming": "programmer",
                 "Laser Cutting": "laser_op", "Bending": "bender", "Buffing": "buffer",
                 "Packaging": "packer", "Dispatching": "dispatcher"}


def mk_worker(client, H, name):
    r = client.post("/users", headers=H["admin"], json={"username": name, "password": "Passw0rd!x",
                                                        "full_name": name.title(), "role": "employee"})
    assert r.status_code == 201, r.text
    return r.json()["id"], login(client, name)


def setup_factory(client, H, n_components=10, qty=5, sheets=20):
    mat = client.post("/materials", headers=H["owner"], json={"name": "SS304", "density_g_cm3": "8.0"}).json()
    cats = {c["name"]: c["id"] for c in client.get("/inventory-categories", headers=H["owner"]).json()}
    stock = client.post("/inventory", headers=H["admin"], json={
        "category_id": cats["Sheets"], "name": "SS304 3mm", "material_id": mat["id"], "thickness_mm": "3",
        "length_mm": "2500", "width_mm": "1250", "storage_location": "Rack A", "opening_quantity": str(sheets)}).json()
    laser = client.post("/machines", headers=H["admin"], json={"name": "Laser 1", "category": "laser"}).json()
    comp = client.post("/companies", headers=H["owner"], json={"name": "Company X", "contact_person": "Mr X"}).json()
    order = client.post("/orders", headers=H["owner"], json={
        "order_number": "1001", "company_id": comp["id"], "priority": 1,
        "expected_delivery": str(date.today() + timedelta(days=10))}).json()
    sub = client.post(f"/orders/{order['id']}/suborders", headers=H["owner"], json={"suborder_number": "1001-A"}).json()
    comps = []
    for i in range(1, n_components + 1):
        r = client.post(f"/suborders/{sub['id']}/components", headers=H["owner"], json={
            "name": f"Bracket {i}", "drawing_number": f"DWG-{i:03d}", "material_id": mat["id"], "thickness_mm": "3",
            "length_mm": "1000", "width_mm": "500", "required_qty": qty})
        assert r.status_code == 201, r.text
        comps.append(r.json())
    return dict(mat=mat, stock=stock, laser=laser, company=comp, order=order, sub=sub, comps=comps)


def steps_of(client, H, comp_id):
    return {s["process"]: s for s in client.get(f"/components/{comp_id}", headers=H["owner"]).json()["steps"]}


def run_stage(client, H, F, workers, stage, qty_each=None, comps=None, **extra):
    """Admin assigns the stage to its worker, the worker records the whole quantity via ONE bulk update."""
    comps = comps or F["comps"]
    uid, wh = workers[STAGE_WORKERS[stage]]
    items = []
    for c in comps:
        st = steps_of(client, H, c["id"])[stage]
        a = client.post(f"/tasks/{st['id']}/assign", headers=H["admin"],
                        json={"assignee_id": uid, "machine_id": F["laser"]["id"] if stage == "Laser Cutting" else None})
        assert a.status_code == 200, a.text
        items.append({"step_id": st["id"], "completed": qty_each if qty_each is not None else c["required_qty"], **extra})
    return client.post("/tasks/bulk-progress", headers=wh, json={"items": items})


def test_full_factory_scenario(client, H):
    F = setup_factory(client, H)
    workers = {n: mk_worker(client, H, n) for n in STAGE_WORKERS.values()}
    stock_id = F["stock"]["id"]

    # default workflow excludes the optional stages; enable Bending for components 1-3 only
    bending = next(p for p in client.get("/processes", headers=H["owner"]).json() if p["name"] == "Bending")
    names = list(steps_of(client, H, F["comps"][0]["id"]))
    assert names == ["Designing", "Nesting", "Programming", "Laser Cutting", "Buffing", "Packaging", "Dispatching"]
    laser_p = next(p for p in client.get("/processes", headers=H["owner"]).json() if p["name"] == "Laser Cutting")
    for c in F["comps"][:3]:
        st = steps_of(client, H, c["id"])
        r = client.post(f"/components/{c['id']}/workflow/steps", headers=H["admin"],
                        json={"process_id": bending["id"], "after_step_id": st["Laser Cutting"]["id"]})
        assert r.status_code == 201, r.text
        assert [s["process"] for s in r.json()["steps"]][3:5] == ["Laser Cutting", "Bending"]

    # reservation: dry run first, then real
    dry = client.post(f"/orders/{F['order']['id']}/reserve-material", headers=H["admin"], json={"dry_run": True}).json()
    assert not dry["has_shortage"]
    assert D(str(client.get(f"/inventory/{stock_id}", headers=H["admin"]).json()["reserved_quantity"])) == 0
    res = client.post(f"/orders/{F['order']['id']}/reserve-material", headers=H["admin"], json={}).json()
    assert not res["has_shortage"] and all(r["status"] == "reserved" for r in res["results"])
    reserved = D(str(client.get(f"/inventory/{stock_id}", headers=H["admin"]).json()["reserved_quantity"]))
    assert D("10.6") < reserved < D("10.7")   # 10 x (1000*500*5 / (2500*1250*0.75)) = 10.667 sheets
    # reserving again must not double-reserve
    again = client.post(f"/orders/{F['order']['id']}/reserve-material", headers=H["admin"], json={}).json()
    assert all(r["status"] == "already_reserved" for r in again["results"])

    # stages 8-10: designing, nesting, programming
    for stage in ("Designing", "Nesting", "Programming"):
        r = run_stage(client, H, F, workers, stage)
        assert r.status_code == 200, r.text
        assert r.json()["saved"] == 10

    # laser operator, in two rounds, with a rejected piece that must be remade (default mode)
    uid, lh = workers["laser_op"]
    r1 = run_stage(client, H, F, workers, "Laser Cutting", qty_each=3)
    assert r1.status_code == 200
    s1 = steps_of(client, H, F["comps"][0]["id"])["Laser Cutting"]
    r = client.post(f"/tasks/{s1['id']}/progress", headers=lh, json={"completed": 0, "rejected": 1, "note": "burnt edge"})
    assert r.status_code == 200
    s1 = steps_of(client, H, F["comps"][0]["id"])["Laser Cutting"]
    assert s1["completed_qty"] == 3 and s1["rejected_qty"] == 1 and s1["pending_qty"] == 2  # remake: pending unchanged
    assert s1["status"] == "partially_completed"
    # bending cannot start before laser is complete
    bst = steps_of(client, H, F["comps"][0]["id"])["Bending"]
    client.post(f"/tasks/{bst['id']}/assign", headers=H["admin"], json={"assignee_id": workers["bender"][0]})
    blocked = client.post(f"/tasks/{bst['id']}/progress", headers=workers["bender"][1], json={"completed": 1})
    assert blocked.status_code == 409 and "Laser Cutting" in blocked.text
    # finish laser (2 more each)
    r2 = client.post("/tasks/bulk-progress", headers=lh, json={"items": [
        {"step_id": steps_of(client, H, c["id"])["Laser Cutting"]["id"], "completed": 2} for c in F["comps"]]})
    assert r2.status_code == 200 and r2.json()["saved"] == 10

    # bending only for 1-3, then buffing / packaging / dispatching for all
    r = run_stage(client, H, F, workers, "Bending", comps=F["comps"][:3])
    assert r.status_code == 200, r.text
    for stage in ("Buffing", "Packaging", "Dispatching"):
        r = run_stage(client, H, F, workers, stage)
        assert r.status_code == 200, r.text

    # ---- verify everything is consistent -------------------------------------------------------
    order = client.get(f"/orders/{F['order']['id']}", headers=H["owner"]).json()
    assert order["status"] == "completed" and order["progress_pct"] == 100.0
    assert order["components_completed"] == 10 and order["completed"] == 50
    for c in F["comps"]:
        comp = client.get(f"/components/{c['id']}", headers=H["owner"]).json()
        assert comp["completed_qty"] == 5 and comp["pending_qty"] == 0
        seq = [s for s in comp["steps"]]
        assert all(s["status"] == "completed" and s["completed_qty"] == 5 for s in seq)
        # timestamps: every step started before it finished, and stages finish in workflow order
        done = [s["completed_at"] for s in seq]
        assert all(s["started_at"] <= s["completed_at"] for s in seq) and done == sorted(done)
    # Bending exists only on the first three
    assert "Bending" in steps_of(client, H, F["comps"][2]["id"]) and "Bending" not in steps_of(client, H, F["comps"][3]["id"])

    # inventory: stock == opening + sum(ledger); reservation fully resolved; scrap recorded for the reject
    with engine.connect() as c:
        row = c.execute(text("select quantity, reserved_quantity from inventory_items where id=:i"), {"i": stock_id}).one()
        led = c.execute(text("select coalesce(sum(qty_delta),0), coalesce(sum(reserved_delta),0) from inventory_transactions "
                             "where item_id=:i"), {"i": stock_id}).one()
        kinds = dict(c.execute(text("select kind, count(*) from inventory_transactions where item_id=:i group by kind"),
                               {"i": stock_id}).all())
        open_res = c.execute(text("select count(*) from material_reservations where status='active'")).scalar()
    # the whole balance is reconstructable from the ledger alone (opening balance is a ledger row too)
    assert row.quantity == led[0] and row.reserved_quantity == led[1] == 0
    assert open_res == 0
    assert kinds.get("reserve", 0) == 10 and kinds.get("consume", 0) >= 10 and kinds.get("scrap", 0) >= 1
    assert D("9") < row.quantity < D("10")   # ~10.667 sheets consumed (incl. the remade piece) of 20

    # worker XP/level is derived data; production records untouched by it
    me = client.get("/auth/me", headers=lh).json()
    assert me["xp"] > 0 and me["level"] >= 2
    # logs: every update attributed to a user and timestamped
    with engine.connect() as c:
        assert c.execute(text("select count(*) from production_logs where user_id is null or created_at is null")).scalar() == 0
        assert c.execute(text("select count(*) from production_logs")).scalar() >= 60
