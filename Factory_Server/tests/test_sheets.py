"""v2.1 Phase 2: sheet inventory (material -> grade -> thickness -> size -> quantity), department issue/return,
adjustments, immutable ledger, consumption reports, configuration permissions, migration 0005."""
from decimal import Decimal
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from app.core.db import SessionLocal, engine
from app.models import Department
from app.services.bootstrap import seed_defaults
from tests.test_integration import setup_factory

D = Decimal


def mats(client, H):
    return {m["name"]: m for m in client.get("/materials", headers=H["owner"]).json()}


def sizes(client, H):
    return {s["name"]: s for s in client.get("/sheet-sizes", headers=H["owner"]).json()}


def add(client, H, mat, thick, qty, size="4 x 8 ft", who="admin", **kw):
    body = {"material_id": mats(client, H)[mat]["id"], "thickness_mm": str(thick), "quantity": str(qty), **kw}
    if size:
        body["sheet_size_id"] = sizes(client, H)[size]["id"]
    return client.post("/sheet-inventory/stock", headers=H[who], json=body)


def dept(db, name="Laser Cutting"):
    d = Department(name=name)
    db.add(d)
    db.commit()
    return d.id


# ------------------------------------------------------------------------------ specifications
def test_predefined_specs_and_sizes(client, H):
    s = client.get("/sheet-inventory/specs", headers=H["employee"]).json()
    fam = {f["family"]: f for f in s["families"]}
    assert set(fam) == {"SS", "MS", "Aluminium", "Copper", "Brass", "GI"}
    assert {g["grade"] for g in fam["SS"]["grades"]} == {"304", "316"}
    ss304 = next(g for g in fam["SS"]["grades"] if g["grade"] == "304")
    assert (float(ss304["min_thickness_mm"]), float(ss304["max_thickness_mm"])) == (0.1, 20.0)
    assert fam["MS"]["grades"][0]["grade"] == "Standard"
    rng = {f: (float(g[0]["min_thickness_mm"]), float(g[0]["max_thickness_mm"])) for f, g in
           ((x["family"], x["grades"]) for x in s["families"] if x["family"] != "SS")}
    assert rng == {"MS": (0.5, 25), "Aluminium": (0.1, 12), "Copper": (0.5, 6), "Brass": (0.5, 6), "GI": (0.5, 6)}
    sz = {x["name"]: x for x in s["sheet_sizes"]}
    assert (float(sz["4 x 8 ft"]["length_mm"]), float(sz["4 x 8 ft"]["width_mm"])) == (2438.4, 1219.2)   # stored in mm
    assert (float(sz["5 x 10 ft"]["length_mm"]), float(sz["5 x 10 ft"]["width_mm"])) == (3048.0, 1524.0)
    assert s["units"]["weight"] == "kg"


def test_seeding_is_idempotent_and_respects_existing(client, H, db):
    before = len(client.get("/materials", headers=H["owner"]).json())
    seed_defaults(db)
    db.commit()
    assert len(client.get("/materials", headers=H["owner"]).json()) == before
    assert len(client.get("/sheet-sizes", headers=H["owner"]).json()) == 2
    # an older install that already had 'MS' with its own density keeps it untouched
    ms = mats(client, H)["MS"]
    client.patch(f"/materials/{ms['id']}", headers=H["admin"], json={"density_g_cm3": "7.9"})
    seed_defaults(db)
    db.commit()
    assert float(mats(client, H)["MS"]["density_g_cm3"]) == 7.9


def test_admin_configures_grades_thicknesses_sizes(client, H):
    r = client.post("/materials", headers=H["admin"], json={"name": "SS 310", "family": "SS", "grade": "310",
                                                           "density_g_cm3": "7.9", "min_thickness_mm": "0.5", "max_thickness_mm": "10"})
    assert r.status_code == 201, r.text
    mid = r.json()["id"]
    assert client.post("/materials", headers=H["admin"], json={"name": "SS310 dup", "family": "SS", "grade": "310"}).status_code == 409
    assert client.post("/materials", headers=H["admin"], json={"name": "Bad", "min_thickness_mm": "5", "max_thickness_mm": "1"}).status_code == 422
    put = client.put(f"/materials/{mid}/thicknesses", headers=H["admin"], json={"thicknesses_mm": ["1", "2", "2", "3.5"]})
    assert put.status_code == 200 and [float(t) for t in put.json()["thicknesses_mm"]] == [1.0, 2.0, 3.5]   # de-duplicated, sorted
    assert client.put(f"/materials/{mid}/thicknesses", headers=H["admin"], json={"thicknesses_mm": ["11"]}).status_code == 422
    assert client.post("/materials", headers=H["employee"], json={"name": "Nope"}).status_code == 403
    assert client.put(f"/materials/{mid}/thicknesses", headers=H["employee"], json={"thicknesses_mm": ["1"]}).status_code == 403
    # new sizes: custom, stored in mm, orientation normalised, no duplicates
    s = client.post("/sheet-sizes", headers=H["admin"], json={"name": "Coil strip", "length_mm": "1000", "width_mm": "2500"})
    assert s.status_code == 201 and float(s.json()["length_mm"]) == 2500
    assert client.post("/sheet-sizes", headers=H["admin"], json={"name": "again", "length_mm": "2500", "width_mm": "1000"}).status_code == 409
    assert client.post("/sheet-sizes", headers=H["employee"], json={"name": "x", "length_mm": "1", "width_mm": "1"}).status_code == 403
    fams = {f["family"]: f for f in client.get("/sheet-inventory/specs", headers=H["admin"]).json()["families"]}
    assert {g["grade"] for g in fams["SS"]["grades"]} == {"304", "316", "310"}                 # extra grade appears in dropdown


# ------------------------------------------------------------------------------ stock entry
def test_add_stock_calculations(client, H):
    r = add(client, H, "SS 304", 2, 18, location="Main Store", supplier="Jindal", purchase_reference="PO-77", kind="purchase")
    assert r.status_code == 201, r.text
    it = r.json()["item"]
    assert float(it["sheet_area_m2"]) == pytest.approx(2.9729, abs=1e-4)           # 2438.4 x 1219.2 mm
    one = 2438.4 * 1219.2 * 2 / 1000 * 7.93 / 1000                                   # kg per sheet
    assert float(it["sheet_weight_kg"]) == pytest.approx(one, abs=0.01)
    assert float(it["total_weight_kg"]) == pytest.approx(18 * one, abs=0.1)
    assert float(it["total_area_m2"]) == pytest.approx(18 * 2.9729, abs=1e-2)
    assert float(it["quantity"]) == 18 and float(it["available_quantity"]) == 18 and float(it["reserved_quantity"]) == 0
    assert it["size_name"] == "4 x 8 ft" and it["family"] == "SS" and it["grade"] == "304"
    hist = client.get(f"/inventory/{it['item_id']}/history", headers=H["admin"]).json()
    assert hist[0]["kind"] == "purchase"
    with SessionLocal() as db:
        row = db.execute(text("select supplier, purchase_reference from inventory_transactions")).one()
    assert row == ("Jindal", "PO-77")


def test_thickness_ranges_enforced(client, H):
    bad = [("SS 304", "0.05"), ("SS 304", "21"), ("MS", "0.4"), ("MS", "26"), ("Copper", "7"), ("Aluminium", "13"), ("GI", "6.5"), ("Brass", "0.2")]
    for m, t in bad:
        assert add(client, H, m, t, 1).status_code == 422, (m, t)
    for m, t in [("SS 304", "0.1"), ("SS 316", "20"), ("MS", "25"), ("Aluminium", "12"), ("Copper", "6"), ("Brass", "0.5"), ("GI", "0.5")]:
        assert add(client, H, m, t, 1).status_code == 201, (m, t)
    assert add(client, H, "MS", 2, 0).status_code == 422                               # zero quantity
    assert add(client, H, "MS", 2, -3).status_code == 422
    assert add(client, H, "MS", 2, 1, who="employee").status_code == 403


def test_one_row_per_spec_and_location_custom_size(client, H):
    a = add(client, H, "MS", 3, 10).json()["item"]
    b = add(client, H, "MS", 3, 5).json()["item"]
    assert a["item_id"] == b["item_id"] and float(b["quantity"]) == 15               # same spec accumulates
    c = add(client, H, "MS", 3, 4, location="Bay 2").json()["item"]
    assert c["item_id"] != a["item_id"]                                              # other location = other row
    cust = add(client, H, "MS", 3, 7, size=None, length_mm="1000", width_mm="2000").json()["item"]
    assert float(cust["length_mm"]) == 2000 and float(cust["width_mm"]) == 1000 and "custom" in cust["size_name"]
    assert float(cust["sheet_area_m2"]) == 2.0
    assert add(client, H, "MS", 3, 1, size=None).status_code == 422                  # neither size nor dimensions
    assert add(client, H, "MS", 3, 1, size=None, length_mm="1000").status_code == 422
    # a custom size equal to a named size is recognised as that size and merges into its row
    same = add(client, H, "MS", 3, 1, size=None, length_mm="1219.2", width_mm="2438.4").json()["item"]
    assert same["item_id"] == a["item_id"] and same["size_name"] == "4 x 8 ft"


def test_idempotent_stock_entry(client, H):
    r1 = add(client, H, "MS", 2, 10, client_op_id="op-1").json()
    r2 = add(client, H, "MS", 2, 10, client_op_id="op-1").json()
    assert r1["transaction_id"] == r2["transaction_id"] and float(r2["item"]["quantity"]) == 10


# ------------------------------------------------------------------------------ display + filters
def test_grouped_display_and_filters(client, H):
    add(client, H, "SS 304", 1, 25)
    add(client, H, "SS 304", 2, 18)
    add(client, H, "SS 304", 3, 12, size="5 x 10 ft")
    add(client, H, "SS 316", 2, 8, location="Bay 2")
    add(client, H, "MS", 5, 30)
    g = client.get("/sheet-inventory", headers=H["admin"]).json()["groups"]
    fam = {x["family"]: x for x in g}
    assert list(fam) == ["MS", "SS"] and len(fam["SS"]["items"]) == 4
    assert float(fam["SS"]["totals"]["quantity"]) == 63 and float(fam["SS"]["totals"]["available_quantity"]) == 63
    assert [(i["grade"], float(i["thickness_mm"]), i["size_name"]) for i in fam["SS"]["items"]] == \
           [("304", 1, "4 x 8 ft"), ("304", 2, "4 x 8 ft"), ("304", 3, "5 x 10 ft"), ("316", 2, "4 x 8 ft")]
    f = lambda q: client.get("/sheet-inventory?" + q, headers=H["admin"]).json()["groups"]
    assert [x["family"] for x in f("material=ss")] == ["SS"]
    assert sum(len(x["items"]) for x in f("material=SS&grade=316")) == 1
    assert sum(len(x["items"]) for x in f("thickness_mm=2")) == 2
    assert sum(len(x["items"]) for x in f(f"size_id={sizes(client, H)['5 x 10 ft']['id']}")) == 1
    assert sum(len(x["items"]) for x in f("location=bay 2")) == 1
    assert client.get("/sheet-inventory?availability=nonsense", headers=H["admin"]).status_code == 422
    assert f("availability=out_of_stock") == []
    assert client.get("/sheet-inventory", headers=H["employee"]).status_code == 403   # employee has no inventory.read


def test_reserved_damaged_and_availability(client, H):
    it = add(client, H, "MS", 2, 20).json()["item"]
    iid = it["item_id"]
    tx = lambda kind, q: client.post(f"/inventory/{iid}/transactions", headers=H["admin"], json={"kind": kind, "quantity": q})
    assert tx("reserve", 6).status_code == 201
    assert tx("damage", 2).status_code == 201
    row = client.get("/sheet-inventory", headers=H["admin"]).json()["groups"][0]["items"][0]
    assert (float(row["quantity"]), float(row["reserved_quantity"]), float(row["available_quantity"]), float(row["damaged_quantity"])) == (18, 6, 12, 2)
    assert tx("remove", 13).status_code == 409                                         # cannot take reserved stock
    client.patch(f"/inventory/{iid}", headers=H["admin"], json={"min_stock": 12})
    assert len(client.get("/sheet-inventory?availability=low_stock", headers=H["admin"]).json()["groups"]) == 1
    assert len(client.get("/sheet-inventory?availability=in_stock", headers=H["admin"]).json()["groups"]) == 1


# ------------------------------------------------------------------------------ issue / return / adjust
def test_department_issue_and_traceability(client, H, db):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=0)
    d = dept(db)
    iid = add(client, H, "MS", 2, 20).json()["item"]["item_id"]
    comp = F["comps"][0]
    body = {"item_id": iid, "quantity": "5", "department_id": d, "order_id": F["order"]["id"], "component_id": comp["id"],
            "purpose": "Laser cutting job"}
    r = client.post("/sheet-inventory/issue", headers=H["admin"], json=body)
    assert r.status_code == 201, r.text
    assert float(r.json()["qty_after"]) == 15
    with SessionLocal() as s:
        row = s.execute(text("select kind, department_id, order_id, component_id, purpose, user_id from inventory_transactions "
                             "where kind='issue'")).one()
    assert row.kind == "issue" and row.department_id == d and row.order_id == F["order"]["id"] and row.component_id == comp["id"]
    assert row.purpose == "Laser cutting job" and row.user_id is not None
    assert client.post("/sheet-inventory/issue", headers=H["admin"], json={**body, "quantity": "50"}).status_code == 409   # not enough
    assert client.post("/sheet-inventory/issue", headers=H["admin"], json={**body, "purpose": ""}).status_code == 422
    assert client.post("/sheet-inventory/issue", headers=H["admin"], json={**body, "department_id": 9999}).status_code == 422
    assert client.post("/sheet-inventory/issue", headers=H["admin"], json={**body, "order_id": 99999}).status_code == 422
    assert client.post("/sheet-inventory/issue", headers=H["employee"], json=body).status_code == 403
    assert client.post("/sheet-inventory/issue", headers=H["admin"], json={**body, "client_op_id": "iss-1"}).status_code == 201
    assert client.post("/sheet-inventory/issue", headers=H["admin"], json={**body, "client_op_id": "iss-1"}).status_code == 201
    left = client.get("/sheet-inventory", headers=H["admin"]).json()["groups"][0]["items"][0]
    assert float(left["quantity"]) == 10                                              # replayed op applied only once


def test_return_limits_and_adjustments(client, H, db):
    d1, d2 = dept(db, "Laser Cutting"), dept(db, "Fabrication")
    iid = add(client, H, "SS 316", 2, 10).json()["item"]["item_id"]
    iss = lambda dep, q: client.post("/sheet-inventory/issue", headers=H["admin"],
                                     json={"item_id": iid, "quantity": str(q), "department_id": dep, "purpose": "cutting"})
    ret = lambda dep, q: client.post("/sheet-inventory/return", headers=H["admin"], json={"item_id": iid, "quantity": str(q), "department_id": dep})
    assert iss(d1, 4).status_code == 201
    assert ret(d2, 1).status_code == 409                                               # d2 never got any
    assert ret(d1, 5).status_code == 409                                               # more than d1 holds
    assert ret(d1, 3).status_code == 201
    assert ret(d1, 2).status_code == 409                                               # only 1 left net
    # corrections are new ledger rows with a mandatory reason
    adj = lambda **kw: client.post(f"/sheet-inventory/{iid}/adjust", headers=H["admin"], json=kw)
    assert adj(delta="-2", reason="").status_code == 422
    assert adj(delta="2", new_quantity="9", reason="both").status_code == 422
    assert adj(reason="neither").status_code == 422
    a = adj(delta="-2", reason="Stock count short")
    assert a.status_code == 201
    # stock is now 10 - 4 + 3 - 2 = 7, so setting it to 8 records a +1 adjustment
    b = adj(new_quantity="8", reason="Recount")
    assert b.status_code == 201 and float(b.json()["delta"]) == 1
    assert adj(new_quantity="8", reason="Same again").status_code == 422              # nothing to adjust
    hist = client.get(f"/inventory/{iid}/history", headers=H["admin"]).json()
    assert [h["kind"] for h in hist][::-1] == ["receipt", "issue", "return", "adjust_out", "adjust_in"]   # nothing rewritten
    assert float(hist[0]["qty_after"]) == 8
    assert adj(delta="-100", reason="too many").status_code == 409                     # never negative
    assert client.post(f"/sheet-inventory/{iid}/adjust", headers=H["employee"], json={"delta": "1", "reason": "hack"}).status_code == 403


def test_ledger_rows_are_immutable(client, H):
    add(client, H, "MS", 2, 5)
    with pytest.raises(DBAPIError):
        with engine.begin() as c:
            c.execute(text("update inventory_transactions set department_id = null, purpose = 'x'"))
    with pytest.raises(DBAPIError):
        with engine.begin() as c:
            c.execute(text("delete from inventory_transactions"))


# ------------------------------------------------------------------------------ reports
def test_consumption_reports(client, H, db):
    F = setup_factory(client, H, n_components=2, qty=5, sheets=0)
    d1, d2 = dept(db, "Laser Cutting"), dept(db, "Fabrication")
    ms = add(client, H, "MS", 2, 30).json()["item"]["item_id"]
    ss = add(client, H, "SS 304", 3, 10).json()["item"]["item_id"]
    c0, c1 = F["comps"][0]["id"], F["comps"][1]["id"]
    oid = F["order"]["id"]
    iss = lambda item, q, dep, comp=None: client.post("/sheet-inventory/issue", headers=H["admin"], json={
        "item_id": item, "quantity": str(q), "department_id": dep, "purpose": "job", **({"component_id": comp} if comp else {})})
    assert iss(ms, 5, d1, c0).status_code == 201
    assert iss(ms, 3, d1, c1).status_code == 201
    assert iss(ss, 2, d2, c0).status_code == 201
    assert client.post("/sheet-inventory/return", headers=H["admin"], json={"item_id": ms, "quantity": "1", "department_id": d1, "component_id": c1}).status_code == 201
    rep = lambda kind, q="": client.get(f"/reports/{kind}{q}", headers=H["admin"])
    r = rep("consumption-by-department").json()
    assert r["columns"][:4] == ["Department", "Material", "Thickness mm", "Sheet size"]
    rows = {(x[0], x[1]): x for x in r["rows"]}
    laser = rows[("Laser Cutting", "MS")]
    assert (laser[4], laser[5], laser[6], laser[7], laser[8]) == (8.0, 0.0, 0.0, 1.0, 7.0)        # issued 8, returned 1, net 7
    assert rows[("Fabrication", "SS 304")][8] == 2.0 and rows[("Fabrication", "SS 304")][3] == "4 x 8 ft"
    assert laser[9] > 0                                                                  # weight in kg
    assert [x[0] for x in rep("consumption-by-department", f"?department_id={d2}").json()["rows"]] == ["Fabrication"]
    byo = rep("consumption-by-order").json()["rows"]
    assert {x[0] for x in byo} == {F["order"]["order_number"]} and sum(x[8] for x in byo) == 9.0
    byc = rep("consumption-by-component").json()["rows"]
    per = {}
    for x in byc:
        per[x[0].split(" / ")[1]] = per.get(x[0].split(" / ")[1], 0) + x[8]
    # c0: 5 MS + 2 SS issued = 7 sheets; c1: 3 MS issued - 1 returned = 2
    assert per == {F["comps"][0]["name"]: 7.0, F["comps"][1]["name"]: 2.0}
    mv = rep("inventory-movement").json()
    assert "Purpose / note" in mv["columns"] and len(mv["rows"]) >= 6
    assert rep("consumption-by-department", "?format=xlsx").status_code == 200
    assert rep("consumption-by-department", "?format=pdf").status_code == 200
    assert client.get("/reports/consumption-by-department", headers=H["employee"]).status_code == 403


# ------------------------------------------------------------------------------ migration
def test_migration_0005_preserves_existing_ledger():
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0004")
    try:
        with engine.begin() as c:
            c.execute(text("insert into inventory_categories (id,name,tracks_sheets) values (1,'Sheets',true)"))
            c.execute(text("insert into materials (id,name,grade,density_g_cm3,is_active) values (1,'SS304','304',7.93,true)"))
            c.execute(text("insert into inventory_items (id,category_id,name,material_id,thickness_mm,length_mm,width_mm,quantity,weight_kg,"
                           "reserved_quantity,unit,storage_location,min_stock) values (1,1,'SS304 2mm',1,2,2438.4,1219.2,10,470,0,'sheet','Main',0)"))
            c.execute(text("insert into inventory_transactions (item_id,kind,qty_delta,weight_delta_kg,reserved_delta,qty_after,weight_after_kg,"
                           "reserved_after,reference_type,note) values (1,'add',10,470,0,10,470,0,'manual','Opening balance')"))
        command.upgrade(cfg, "head")
        with engine.begin() as c:
            r = c.execute(text("select kind, qty_delta, note, department_id, order_id, component_id, employee_id, purpose, supplier "
                               "from inventory_transactions")).one()
            assert tuple(r) == ("add", 10, "Opening balance", None, None, None, None, "", "")      # history intact, new columns empty
            m = c.execute(text("select name, family, min_thickness_mm, max_thickness_mm from materials")).one()
            assert tuple(m) == ("SS304", "", None, None)                                              # old material untouched
    finally:
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
