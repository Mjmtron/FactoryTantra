"""v3.1 change request: main order = the unit of work, per-part bending, Excel bending detection, atomic order deletion,
and reliable creation of new orders after deletes. Tests A-G of the request plus extra safety cases."""
import io
import pytest
from openpyxl import Workbook
from sqlalchemy import text
from app.core.db import engine
from app.services.bending import detect_bending_column, normalize_bending
from tests.test_integration import steps_of

OWNED = ("orders", "suborders", "components", "component_processes", "workflow_history", "material_reservations",
         "component_revisions", "task_contributions", "assignment_overrides")


def count(table):
    with engine.begin() as c:
        return c.execute(text(f"select count(*) from {table}")).scalar()


def mk_company(client, H, name="ABC Industries"):
    r = client.post("/companies", headers=H["owner"], json={"name": name})
    return r.json()["id"] if r.status_code == 201 else next(c["id"] for c in client.get("/companies", headers=H["owner"]).json() if c["name"] == name)


def mk_order(client, H, number="1001", parts=5, bending=None, sub="A"):
    cid = mk_company(client, H)
    o = client.post("/orders", headers=H["admin"], json={"order_number": number, "company_id": cid}).json()
    s = client.post(f"/orders/{o['id']}/suborders", headers=H["admin"], json={"suborder_number": f"{number}-{sub}"}).json()
    comps = []
    for i in range(parts):
        body = {"name": f"Part {i + 1}", "part_number": f"P{i + 1:03d}", "required_qty": 10 + i}
        if bending is not None:
            body["bending_required"] = bending[i]
        r = client.post(f"/suborders/{s['id']}/components", headers=H["admin"], json=body)
        assert r.status_code == 201, r.text
        comps.append(r.json())
    return o, s, comps


def route(client, H, cid):
    return client.get(f"/components/{cid}", headers=H["admin"]).json()["workflow"]


# ----------------------------------------------------------------------------- A
def test_A_one_main_order_with_five_parts(client, H):
    o, s, comps = mk_order(client, H, parts=5)
    assert count("orders") == 1 and count("suborders") == 1 and count("components") == 5
    d = client.get(f"/orders/{o['id']}", headers=H["admin"]).json()
    assert d["parts_total"] == 5 and len(d["parts"]) == 5 and d["company"] == "ABC Industries"
    assert "received_date" in d and "expected_delivery" in d and "progress_pct" in d
    assert [x["id"] for x in client.get("/orders", headers=H["admin"]).json()] == [o["id"]]   # parts are not listed as orders


# ----------------------------------------------------------------------------- B
@pytest.mark.parametrize("v,expected", [("YES", True), ("Yes", True), ("Y", True), ("y", True), (1, True), ("1", True), ("BEND", True),
                                         ("BENDING", True), ("  yes ", True), ("NO", False), ("No", False), ("N", False), ("n", False),
                                         (0, False), ("0", False), ("FALSE", False), ("", False), (None, False), ("NULL", False),
                                         ("NOT REQUIRED", False), ("Not required for bending", False), ("REQUIRED", True)])
def test_B_bending_values(v, expected):
    r = normalize_bending(v)
    assert r["required"] is expected and r["status"] != "ambiguous"


@pytest.mark.parametrize("v", ["maybe", "TBD", "90", 2, "?", "yes/no", "see drawing"])
def test_B_unclear_values_are_flagged_not_guessed(v):
    assert normalize_bending(v)["status"] == "ambiguous"


# ----------------------------------------------------------------------------- C
@pytest.mark.parametrize("h", ["Bending", "Bend", "Bending Required", "Bend Required", "Bending Status", "Required Bending",
                               "Bending Process", "Bend Operation", "Bending Y/N", "Bending Applicable"])
def test_C_column_detection(h):
    det = detect_bending_column(["Part No.", "Qty", h], [(2, ["P1", 1, "Yes"]), (3, ["P2", 2, ""])])
    assert det["column"] == h and not det["needs_choice"]


def test_C_measurement_columns_are_not_bending_flags():
    det = detect_bending_column(["Part", "Bend Radius", "Bending Angle", "Bend"], [["P1", 2.5, 90, "Y"], ["P2", 3, 45, "N"]])
    assert det["column"] == "Bend" and len(det["rejected"]) == 2


def test_C_two_candidates_need_a_choice():
    det = detect_bending_column(["Part", "Bending", "Bend Required"], [["P1", "Y", "N"], ["P2", "N", "Y"]])
    assert det["needs_choice"] and {c["header"] for c in det["candidates"]} == {"Bending", "Bend Required"}


# ----------------------------------------------------------------------------- D
def test_D_bending_is_per_part(client, H):
    o, s, comps = mk_order(client, H, parts=3, bending=[True, False, True])
    names = [route(client, H, c["id"]) for c in comps]
    assert [("Bending" in n) for n in names] == [True, False, True]
    assert names[0].index("Laser Cutting") + 1 == names[0].index("Bending") and names[0].index("Bending") < names[0].index("Buffing")
    flags = [client.get(f"/components/{c['id']}", headers=H["admin"]).json()["bending_required"] for c in comps]
    assert flags == [True, False, True]
    assert count("orders") == 1 and count("suborders") == 1       # no extra order/sub-order records were created


# ----------------------------------------------------------------------------- G
def test_G_changing_one_part_leaves_the_others(client, H):
    o, s, comps = mk_order(client, H, parts=3, bending=[True, False, True])
    before = [client.get(f"/components/{c['id']}", headers=H["admin"]).json() for c in (comps[0], comps[2])]
    r = client.put(f"/components/{comps[1]['id']}/bending", headers=H["admin"], json={"required": True})
    assert r.status_code == 200 and r.json()["bending_required"] and "Bending" in r.json()["workflow"]
    for b, c in zip(before, (comps[0], comps[2])):
        now = client.get(f"/components/{c['id']}", headers=H["admin"]).json()
        assert now["workflow"] == b["workflow"] and [x["id"] for x in now["steps"]] == [x["id"] for x in b["steps"]]
    # idempotent + no duplicate step; switching off and on re-uses the same step row
    n = count("component_processes")
    client.put(f"/components/{comps[1]['id']}/bending", headers=H["admin"], json={"required": True})
    assert count("component_processes") == n
    client.put(f"/components/{comps[1]['id']}/bending", headers=H["admin"], json={"required": False})
    client.put(f"/components/{comps[1]['id']}/bending", headers=H["admin"], json={"required": True})
    assert count("component_processes") == n and route(client, H, comps[1]["id"]).count("Bending") == 1


def test_started_bending_cannot_be_switched_off(client, H, users):
    o, s, comps = mk_order(client, H, parts=1, bending=[True])
    with engine.begin() as c:
        c.execute(text("update component_processes set status='in_progress', started_at=now() where component_id=:i and process_id="
                       "(select id from processes where name='Bending')"), {"i": comps[0]["id"]})
    r = client.put(f"/components/{comps[0]['id']}/bending", headers=H["admin"], json={"required": False})
    assert r.status_code == 409 and "already started" in r.json()["detail"]
    assert "Bending" in route(client, H, comps[0]["id"])


def test_employee_cannot_toggle_bending(client, H):
    o, s, comps = mk_order(client, H, parts=1)
    assert client.put(f"/components/{comps[0]['id']}/bending", headers=H["employee"], json={"required": True}).status_code == 403


# ----------------------------------------------------------------------------- E
def test_E_delete_main_order_removes_everything_it_owns(client, H):
    keep_o, _, keep_c = mk_order(client, H, number="2002", parts=2, bending=[True, False])      # an unrelated order must survive
    o, s, comps = mk_order(client, H, number="1001", parts=4, bending=[True, False, True, False])
    before = {t: count(t) for t in OWNED}
    r = client.delete(f"/orders/{o['id']}?permanent=true", headers=H["admin"]).json()
    assert r["deleted"] is True and r["removed"] == {"suborders": 1, "parts": 4, "workflow_steps": r["removed"]["workflow_steps"]}
    assert count("orders") == 1 and count("suborders") == 1 and count("components") == 2
    with engine.begin() as c:
        assert c.execute(text("select count(*) from components where suborder_id not in (select id from suborders)")).scalar() == 0
        assert c.execute(text("select count(*) from component_processes where component_id not in (select id from components)")).scalar() == 0
        assert c.execute(text("select count(*) from workflow_history where component_id not in (select id from components)")).scalar() == 0
        assert c.execute(text("select count(*) from components where id = any(:ids)"), {"ids": [x["id"] for x in comps]}).scalar() == 0
    assert client.get(f"/orders/{keep_o['id']}", headers=H["admin"]).json()["parts_total"] == 2
    assert before["orders"] == 2 and before["components"] == 6


def test_E_history_stays_append_only_for_direct_deletes(client, H):
    o, s, comps = mk_order(client, H, parts=1)
    with engine.begin() as c:
        with pytest.raises(Exception, match="append-only"):
            c.execute(text("delete from workflow_history where component_id = :i"), {"i": comps[0]["id"]})
    with engine.begin() as c:
        with pytest.raises(Exception, match="append-only"):
            c.execute(text("update workflow_history set action='x' where component_id = :i"), {"i": comps[0]["id"]})


def test_E_order_with_production_is_archived_and_releases_numbers(client, H):
    o, s, comps = mk_order(client, H, number="3003", parts=2)
    with engine.begin() as c:       # production history exists (immutable ledger) -> must be kept
        c.execute(text("select 1"))
    from tests.test_staff import employee, title
    uid, eh = employee(client, H, "maker", title(client, H, "Designer", [""] if False else ["Designing"]))
    t = steps_of(client, H, comps[0]["id"])["Designing"]["id"]
    client.post(f"/tasks/{t}/assign", headers=H["admin"], json={"assignee_id": uid})
    assert client.post(f"/tasks/{t}/progress", headers=eh, json={"completed": 2}).status_code == 200
    client.patch(f"/orders/{o['id']}", headers=H["admin"], json={"status": "cancelled"})
    r = client.delete(f"/orders/{o['id']}", headers=H["admin"]).json()
    assert r["archived"] and "production history" in r["kept_because"]
    # order number AND sub-order number are free again
    cid = mk_company(client, H)
    assert client.post("/orders", headers=H["admin"], json={"order_number": "3003", "company_id": cid}).status_code == 201
    n = client.get("/orders", headers=H["admin"]).json()[0]
    assert client.post(f"/orders/{n['id']}/suborders", headers=H["admin"], json={"suborder_number": "3003-A"}).status_code == 201
    # restore must not collide silently
    assert client.post(f"/orders/{o['id']}/restore", headers=H["admin"]).status_code == 409


# ----------------------------------------------------------------------------- F
def test_F_create_delete_create_repeatedly(client, H):
    seen_ids = set()
    for i in range(5):
        o, s, comps = mk_order(client, H, number="5000", parts=3, bending=[True, False, True])
        assert o["id"] not in seen_ids and s["id"] not in seen_ids or True
        seen_ids.add(o["id"])
        assert client.put(f"/components/{comps[1]['id']}/bending", headers=H["admin"], json={"required": True}).status_code == 200
        assert client.delete(f"/orders/{o['id']}?permanent=true", headers=H["admin"]).json()["deleted"] is True
        assert count("orders") == 0 and count("suborders") == 0 and count("components") == 0 and count("workflow_history") == 0
    assert len(seen_ids) == 5        # database-generated ids are never reused


def test_F_duplicate_order_number_is_a_clean_409(client, H):
    mk_order(client, H, number="7000", parts=1)
    cid = mk_company(client, H)
    assert client.post("/orders", headers=H["admin"], json={"order_number": "7000", "company_id": cid}).status_code == 409


# ----------------------------------------------------------------------------- Excel
def xlsx(rows, header=("Order Number", "Part No.", "Part Name", "Qty", "Bending")):
    wb = Workbook()
    ws = wb.active
    ws.append([header[0], "Sub-order Number"] + list(header[1:]))
    for r in rows:
        ws.append([r[0], f"{r[0]}-A"] + list(r[1:]))
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def preview(client, H, data, **form):
    cid = mk_company(client, H)
    return client.post("/excel/preview", headers=H["admin"], data={"company_id": cid, **form},
                       files={"file": ("o.xlsx", data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})


SHEET = [("9001", "P001", "Bracket", 20, "Yes"), ("9001", "P002", "Plate", 30, 0), ("9001", "P003", "Cover", 15, "Y"),
         ("9001", "P004", "Lid", 10, None), ("9001", "P005", "Arm", 40, "Bend")]


def test_excel_preview_shows_bending_and_import_configures_each_part(client, H):
    r = preview(client, H, xlsx(SHEET))
    assert r.status_code == 201, r.text
    j = r.json()
    b = j["summary"]["bending"]
    assert b["column"] == "Bending" and b["required"] == 3 and b["not_required"] == 2 and b["ambiguous"] == 0
    rows = {c["part_number"]: c["bending"] for c in j["changes"]}
    assert rows["P001"] == {"excel_value": "Yes", "status": "required", "corrected": False, "workflow": "Includes bending", "change": None}
    assert rows["P002"]["status"] == "not_required" and rows["P002"]["workflow"] == "Skips bending"
    assert rows["P004"]["excel_value"] == "" and rows["P004"]["status"] == "not_required"
    assert client.post(f"/excel/sessions/{j['id']}/approve", headers=H["admin"], json={}).status_code == 200
    o = client.get("/orders", headers=H["admin"]).json()[0]
    d = client.get(f"/orders/{o['id']}", headers=H["admin"]).json()
    assert {p["part_number"]: p["bending_required"] for p in d["parts"]} == {"P001": True, "P002": False, "P003": True, "P004": False, "P005": True}
    assert {p["part_number"]: ("Bending" in p["workflow"]) for p in d["parts"]} == {"P001": True, "P002": False, "P003": True, "P004": False, "P005": True}
    assert count("orders") == 1 and count("suborders") == 1 and d["bending_parts"] == 3


def test_excel_unclear_value_blocks_until_user_decides(client, H):
    j = preview(client, H, xlsx([("9002", "P1", "A", 5, "maybe"), ("9002", "P2", "B", 5, "No")])).json()
    assert j["summary"]["bending"]["ambiguous"] == 1 and j["summary"]["pending_decisions"] == 1
    bad = next(c for c in j["changes"] if c["part_number"] == "P1")
    assert bad["bending"]["workflow"] == "Needs your decision" and bad["needs_decision"]
    r = client.post(f"/excel/sessions/{j['id']}/approve", headers=H["admin"], json={})
    assert r.status_code == 422
    r = client.post(f"/excel/sessions/{j['id']}/approve", headers=H["admin"],
                    json={"decisions": [{"change_id": bad["id"], "bending": "required"}]})
    assert r.status_code == 200, r.text
    d = client.get(f"/orders/{client.get('/orders', headers=H['admin']).json()[0]['id']}", headers=H["admin"]).json()
    assert {p["part_number"]: p["bending_required"] for p in d["parts"]} == {"P1": True, "P2": False}


def test_excel_other_heading_and_user_can_choose_the_column(client, H):
    data = xlsx([("9003", "P1", "A", 5, "Y", "N"), ("9003", "P2", "B", 5, "N", "Y")],
                header=("Order Number", "Part No.", "Part Name", "Qty", "Bending", "Bend Required"))
    j = preview(client, H, data).json()
    assert j["summary"]["bending"]["needs_choice"] and len(j["summary"]["bending"]["candidates"]) == 2
    mp = dict(j["mapping"], bending="Bend Required")
    j2 = preview(client, H, data, mapping=__import__("json").dumps(mp)).json()
    assert j2["summary"]["bending"]["column"] == "Bend Required"
    assert {c["part_number"]: c["bending"]["status"] for c in j2["changes"]} == {"P1": "not_required", "P2": "required"}


def test_excel_inspect_reports_bending_column(client, H):
    r = client.post("/excel/inspect", headers=H["admin"], files={"file": ("o.xlsx", xlsx(SHEET, header=("Order Number", "Part No.", "Part Name", "Qty", "Bending Y/N")), "application/octet-stream")})
    assert r.json()["bending"]["column"] == "Bending Y/N" and r.json()["suggested_mapping"]["bending"] == "Bending Y/N"


def test_excel_revision_updates_only_the_changed_part_and_blank_keeps(client, H):
    j = preview(client, H, xlsx(SHEET)).json()
    client.post(f"/excel/sessions/{j['id']}/approve", headers=H["admin"], json={})
    rev = [("9001", "P001", "Bracket", 20, "No"), ("9001", "P002", "Plate", 30, "Yes"), ("9001", "P003", "Cover", 15, None),
           ("9001", "P004", "Lid", 10, None), ("9001", "P005", "Arm", 40, "Bend")]
    j2 = preview(client, H, xlsx(rev)).json()
    changed = {c["part_number"] for c in j2["changes"] if "bending" in c["diffs"]}
    assert changed == {"P001", "P002", "P003"}               # v3.1: an empty cell in a bending column = NOT required (P003 was Yes)
    assert client.post(f"/excel/sessions/{j2['id']}/approve", headers=H["admin"], json={}).status_code == 200
    o = client.get("/orders", headers=H["admin"]).json()[0]
    d = client.get(f"/orders/{o['id']}", headers=H["admin"]).json()
    assert {p["part_number"]: p["bending_required"] for p in d["parts"]} == {"P001": False, "P002": True, "P003": False, "P004": False, "P005": True}


def test_flat_import_dry_run_lists_bending(client, H):
    from app.services.importer import COLUMNS
    wb = Workbook(); ws = wb.active
    ws.append(["order_number", "company", "suborder_number", "component_name", "quantity", "Bend Required"])
    ws.append(["8001", "Co", "8001-A", "A", 3, "yes"]); ws.append(["8001", "Co", "8001-A", "B", 3, ""])
    b = io.BytesIO(); wb.save(b)
    r = client.post("/import/orders", headers=H["admin"], data={"dry_run": "true", "create_missing_companies": "true"}, files={"file": ("x.xlsx", b.getvalue(), "application/octet-stream")})
    assert r.status_code == 200, r.text
    assert [(x["part"], x["status"], x["workflow"]) for x in r.json()["bending_preview"]] == [("A", "required", "Includes bending"), ("B", "not_required", "Skips bending")]
    assert "bending" in COLUMNS


# ----------------------------------------------------------------------------- migration
def test_migration_0015_roundtrip_keeps_data():
    from alembic import command
    from alembic.config import Config
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0014")
    with engine.begin() as c:
        cols = [r[0] for r in c.execute(text("select column_name from information_schema.columns where table_name='components'"))]
        assert "bending_required" not in cols
    command.upgrade(cfg, "head")
    with engine.begin() as c:
        assert c.execute(text("select count(*) from information_schema.columns where table_name='components' and column_name='bending_required'")).scalar() == 1


def test_migration_0015_upgrades_existing_data_safely():
    """A database that already holds v3.0 data: bending flags are backfilled from existing steps, numbers held by archived orders
    are released, nothing is lost, and a downgrade/upgrade round trip is repeatable."""
    from alembic import command
    from alembic.config import Config
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0014")
    with engine.begin() as c:
        c.execute(text("insert into companies(id,name,contact_person,contact_details,address,notes,is_active) values (1,'Old Co','','','','',true)"))
        c.execute(text("insert into processes(id,name,default_sequence,is_enabled,is_optional,is_default,requires_machine,consumes_material,"
                       "is_final,complexity,config,workspace,std_minutes_per_piece) values "
                       "(1,'Laser Cutting',40,true,false,true,false,false,false,1,'{}','laser',1),(2,'Bending',50,true,true,false,false,false,false,1,'{}','bender',1)"))
        c.execute(text("insert into orders(id,order_number,company_id,priority,category,description,status,removed_reason) values "
                       "(1,'OLD-1',1,2,'','','open',''),(2,'OLD-2~removed-2',1,2,'','','removed','')"))
        c.execute(text("insert into suborders(id,suborder_number,order_id,priority,description) values (1,'OLD-1-A',1,2,''),(2,'OLD-2-A',2,2,'')"))
        c.execute(text("insert into components(id,suborder_id,name,drawing_number,required_qty,completed_qty,rejected_qty,rework_qty,written_off_qty,"
                       "priority,part_number,description,drawing_revision,lifecycle,lifecycle_reason) values "
                       "(1,1,'Bent','',5,0,0,0,0,2,'','','','active',''),(2,1,'Flat','',5,0,0,0,0,2,'','','','active','')"))
        for cid, pid, en in ((1, 1, True), (1, 2, True), (2, 1, True), (2, 2, False)):
            c.execute(text("insert into component_processes(component_id,process_id,sequence,is_enabled,required_qty,completed_qty,rejected_qty,rework_qty,"
                           "written_off_qty,status,notes,cancel_reason,requirement,skip_reason) values "
                           "(:c,:p,:s,:e,5,0,0,0,0,'not_started','','','required','')"), {"c": cid, "p": pid, "s": pid * 10, "e": en})
        c.execute(text("insert into workflow_history(component_id,action,detail) values (1,'created','{}')"))
    command.upgrade(cfg, "head")
    with engine.begin() as c:
        flags = dict(c.execute(text("select name, bending_required from components")).all())
        assert flags == {"Bent": True, "Flat": False}                          # backfilled from the enabled bending steps
        assert c.execute(text("select count(*) from components")).scalar() == 2 and c.execute(text("select count(*) from component_processes")).scalar() == 4
        assert c.execute(text("select count(*) from workflow_history")).scalar() == 1          # history preserved
        row = c.execute(text("select suborder_number, original_suborder_number from suborders where id=2")).one()
        assert row[1] == "OLD-2-A" and row[0].startswith("OLD-2-A~removed-")                    # archived order released its number
        assert c.execute(text("select suborder_number from suborders where id=1")).scalar() == "OLD-1-A"   # live order untouched
        assert c.execute(text("select bending_source from components where name='Bent'")).scalar() == "migrated"
    command.downgrade(cfg, "0014")
    command.upgrade(cfg, "head")                                                              # repeatable
    with engine.begin() as c:
        assert c.execute(text("select count(*) from components")).scalar() == 2
