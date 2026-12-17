"""v3.1: whole-order updates, order-based XP, handover, notification consolidation, QR labels, inspections, order board."""
import io
import pytest
from sqlalchemy import select, text
from app.core.db import engine
from app.models import Employee, Notification, OrderEvent, OrderXpAward, XpTransaction
from app.services import order_xp
from tests.conftest import login


def mk_user(client, H, name, title_id=None):
    r = client.post("/users", headers=H["admin"], json={"username": name, "password": "Passw0rd!x", "full_name": name.title(),
                                                        "role": "employee", "job_title_id": title_id})
    assert r.status_code == 201, r.text
    return r.json()["id"], login(client, name)


@pytest.fixture()
def F(client, H):
    procs = {p["name"]: p["id"] for p in client.get("/processes", headers=H["admin"]).json()}
    titles = {}
    for n in ("Nesting", "Laser Cutting", "Bending", "Buffing", "Packaging"):
        r = client.post("/job-titles", headers=H["admin"], json={"name": f"{n} operator", "process_ids": [procs[n]]})
        assert r.status_code == 201, r.text
        titles[n] = r.json()["id"]
    w = {}
    for key, title in (("nester_a", "Nesting"), ("nester_b", "Nesting"), ("laser_b", "Laser Cutting"), ("bender_c", "Bending"),
                       ("buffer_d", "Buffing")):
        w[key] = mk_user(client, H, key, titles[title])
    return {"procs": procs, "w": w}


def mk_order(client, H, F, number="FT-1025", qtys=(10, 20, 15, 25, 30), bending=(True, False, True, False, False),
             company="ABC Industries", delivery=None, drawings=None):
    cid = next((c["id"] for c in client.get("/companies", headers=H["owner"]).json() if c["name"] == company), None) \
        or client.post("/companies", headers=H["owner"], json={"name": company}).json()["id"]
    body = {"order_number": number, "company_id": cid}
    if delivery:
        body["expected_delivery"] = delivery
    o = client.post("/orders", headers=H["admin"], json=body).json()
    s = client.post(f"/orders/{o['id']}/suborders", headers=H["admin"], json={"suborder_number": f"{number}-A"}).json()
    p = F["procs"]
    comps = []
    for i, q in enumerate(qtys):
        r = client.post(f"/suborders/{s['id']}/components", headers=H["admin"], json={
            "name": f"Part {i + 1}", "drawing_number": (drawings or [f"A{i + 1:03d}" for i in range(len(qtys))])[i], "required_qty": q,
            "process_ids": [p["Nesting"], p["Laser Cutting"], p["Buffing"], p["Packaging"]], "bending_required": bending[i]})
        assert r.status_code == 201, r.text
        comps.append(r.json())
    return o, s, comps


def upd(client, hdr, oid, pid, action, **kw):
    return client.post(f"/orders/{oid}/stages/{pid}/update", headers=hdr, json={"action": action, **kw})


def notes(client, hdr, kind=None):
    return [n for n in client.get("/notifications?limit=500", headers=hdr).json() if kind is None or n["kind"] == kind]


def steps(client, H, cid):
    return {s["process"]: s for s in client.get(f"/components/{cid}", headers=H["owner"]).json()["steps"]}


# ----------------------------------------------------------------------------- 1. whole order update
def test_whole_order_nesting_start_and_complete(client, H, F):
    o, s, comps = mk_order(client, H, F)
    nid, nh = F["w"]["nester_a"]
    N = F["procs"]["Nesting"]
    r = upd(client, nh, o["id"], N, "start", note="starting nesting")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["whole_order"] and j["updated"] == 5 and j["failed"] == 0
    r = upd(client, nh, o["id"], N, "complete", note="all sheets nested")
    j = r.json()
    assert j["updated"] == 5 and j["stage_completed"] is True and j["stage"]["done"] == 5
    for c in comps:
        assert steps(client, H, c["id"])["Nesting"]["status"] == "completed"
    with engine.begin() as c:        # every part keeps its OWN immutable production record
        assert c.execute(text("select count(*) from production_logs where user_id=:u and completed_delta>0"), {"u": nid}).scalar() == 5
    tl = client.get(f"/orders/{o['id']}/timeline", headers=H["admin"]).json()
    kinds = [e["kind"] for e in tl]
    assert kinds.count("stage_started") == 1 and kinds.count("stage_update") == 2 and kinds.count("stage_completed") == 1
    assert "handover" in kinds and any("Nesting completed" in e["text"] for e in tl)
    # ONE consolidated completion notice for the supervisors, not five
    assert len(notes(client, H["admin"], "task_completed")) == 1
    assert len(notes(client, H["admin"], "stage_progress")) == 0


def test_individual_part_update_does_not_touch_others(client, H, F):
    o, s, comps = mk_order(client, H, F)
    _, nh = F["w"]["nester_a"]
    N = F["procs"]["Nesting"]
    r = upd(client, nh, o["id"], N, "complete", part_ids=[comps[0]["id"]])
    assert r.json()["updated"] == 1 and not r.json()["whole_order"]
    assert steps(client, H, comps[0]["id"])["Nesting"]["status"] == "completed"
    assert steps(client, H, comps[1]["id"])["Nesting"]["status"] in ("not_started", "assigned")
    # partial progress = ONE grouped notice that is refreshed, not one per update
    upd(client, nh, o["id"], N, "complete", part_ids=[comps[1]["id"]])
    upd(client, nh, o["id"], N, "complete", part_ids=[comps[2]["id"]])
    prog = notes(client, H["admin"], "stage_progress")
    assert len(prog) == 1 and "3/5" in prog[0]["body"] and prog[0]["title"].startswith("ABC INDUSTRIES")


def test_mixed_statuses_skip_hold_done_and_dependencies(client, H, F):
    o, s, comps = mk_order(client, H, F)
    _, nh = F["w"]["nester_a"]
    _, lh = F["w"]["laser_b"]
    N, L = F["procs"]["Nesting"], F["procs"]["Laser Cutting"]
    upd(client, nh, o["id"], N, "complete", part_ids=[comps[0]["id"]])
    assert upd(client, nh, o["id"], N, "hold", part_ids=[comps[1]["id"]], note="sheet damaged").json()["updated"] == 1
    j = upd(client, nh, o["id"], N, "complete").json()
    reasons = {i["part"]: i["code"] for i in j["items"] if i["outcome"] == "skipped"}
    assert reasons["A001"] == "already_completed" and reasons["A002"] == "on_hold"
    assert j["updated"] == 3 and j["stage_completed"] is False          # one part still held: stage is NOT complete
    # laser may only start the parts whose nesting is finished
    j = upd(client, lh, o["id"], L, "start").json()
    assert j["updated"] == 4 and {i["part"] for i in j["items"] if i["code"] == "waiting"} == {"A002"}
    # dry run changes nothing
    d = upd(client, lh, o["id"], L, "complete", dry_run=True).json()
    assert d["dry_run"] and steps(client, H, comps[0]["id"])["Laser Cutting"]["status"] != "completed"


def test_bending_skipped_for_parts_that_do_not_need_it(client, H, F):
    o, s, comps = mk_order(client, H, F)
    B = F["procs"]["Bending"]
    _, bh = F["w"]["bender_c"]
    ov = client.get(f"/orders/{o['id']}/overview?process_id={B}", headers=H["admin"]).json()
    assert [p["stage_status"] == "not_required" for p in ov["parts"]] == [False, True, False, True, True]
    j = upd(client, bh, o["id"], B, "start").json()
    assert j["skipped_reasons"].get("not_required") == 3
    assert sum(1 for i in j["items"] if i["outcome"] == "failed") == 0


def test_idempotent_replay_and_foreign_parts(client, H, F):
    o, s, comps = mk_order(client, H, F)
    o2, _, comps2 = mk_order(client, H, F, number="FT-2000")
    _, nh = F["w"]["nester_a"]
    N = F["procs"]["Nesting"]
    a = upd(client, nh, o["id"], N, "complete", client_op_id="op-1").json()
    b = upd(client, nh, o["id"], N, "complete", client_op_id="op-1").json()
    assert b["replayed"] is True and b["updated"] == a["updated"]
    with engine.begin() as c:
        assert c.execute(text("select count(*) from production_logs")).scalar() == 5
    assert upd(client, nh, o["id"], N, "complete", part_ids=[comps2[0]["id"]]).status_code == 422
    assert upd(client, H["employee"], o["id"], N, "complete").json()["updated"] == 0   # not eligible: nothing changes


def test_failures_are_reported_and_atomic_saves_nothing(client, H, F):
    o, s, comps = mk_order(client, H, F)
    _, nh = F["w"]["nester_a"]
    N = F["procs"]["Nesting"]
    assert upd(client, nh, o["id"], N, "complete", machine_id=99999).status_code == 422      # unknown machine: clean error
    m = client.post("/machines", headers=H["admin"], json={"name": "Nester PC", "category": "cad"}).json()
    client.post(f"/machines/{m['id']}/status", headers=H["admin"], json={"status": "faulty", "note": "down"})
    j = upd(client, nh, o["id"], N, "complete", machine_id=m["id"]).json()                   # reported, nothing half-done
    assert j["failed"] == 5 and j["updated"] == 0 and "faulty" in j["items"][0]["reason"]
    r = upd(client, nh, o["id"], N, "complete", machine_id=m["id"], atomic=True)
    assert r.status_code == 422 and len(r.json()["detail"]["failed"]) == 5
    with engine.begin() as c:
        assert c.execute(text("select count(*) from production_logs")).scalar() == 0
    for c_ in comps:
        assert steps(client, H, c_["id"])["Nesting"]["status"] != "completed"


# ----------------------------------------------------------------------------- 2. handover
def test_handover_context_and_next_stage_routing(client, H, F):
    o, s, comps = mk_order(client, H, F)
    nid, nh = F["w"]["nester_a"]
    lid, lh = F["w"]["laser_b"]
    N, L = F["procs"]["Nesting"], F["procs"]["Laser Cutting"]
    upd(client, nh, o["id"], N, "start", note="nested on sheet 4x8")
    j = upd(client, nh, o["id"], N, "complete").json()
    assert j["handover"] and j["handover"][0]["to"] == "Laser Cutting" and lid in j["handover"][0]["recipients"]
    n = notes(client, lh, "order_handover")
    assert len(n) == 1 and n[0]["title"] == "ABC INDUSTRIES - NEW ORDER READY FOR LASER CUTTING"
    ctx = n[0]["payload"]["context"]
    assert ctx["order_number"] == "FT-1025" and ctx["previous"]["process"] == "Nesting"
    assert ctx["previous"]["completed_by"] == ["Nester_A"] and ctx["previous"]["started_at"] and ctx["previous"]["completed_at"]
    assert "nested on sheet 4x8" in ctx["remarks"] and ctx["parts"] == 5
    assert "Previous operation: Nesting" in n[0]["body"] and "Completed by: Nester_A" in n[0]["body"]
    # ineligible employees are not told
    assert notes(client, F["w"]["buffer_d"][1], "order_handover") == []
    # after laser: bending only for the parts that need it, buffing for the others
    upd(client, lh, o["id"], L, "complete")
    bn = notes(client, F["w"]["bender_c"][1], "order_handover")
    assert len(bn) == 1 and bn[0]["payload"]["context"]["parts"] == 2
    un = notes(client, F["w"]["buffer_d"][1], "order_handover")
    assert len(un) == 1 and un[0]["payload"]["context"]["parts"] == 3


def test_handover_respects_leave_and_auto_assign_switch(client, H, F):
    o, s, comps = mk_order(client, H, F)
    lid, lh = F["w"]["laser_b"]
    client.patch(f"/employees/{lid}/availability", headers=H["admin"], json={"availability": "on_leave"})
    with engine.begin() as c:
        c.execute(text("update employees set availability='on_leave' where user_id=:u"), {"u": lid})
    _, nh = F["w"]["nester_a"]
    j = upd(client, nh, o["id"], F["procs"]["Nesting"], "complete").json()
    assert j["handover"][0]["recipients"] == [] and notes(client, lh, "order_handover") == []
    assert len(notes(client, H["admin"], "handover_unstaffed")) == 1


def test_auto_assign_gives_a_whole_stage_to_one_employee(client, H, F):
    client.put("/settings/auto-assign", headers=H["admin"], json={"enabled": True})
    o, s, comps = mk_order(client, H, F)
    with engine.begin() as c:
        owners = c.execute(text("select distinct assigned_user_id from component_processes cp join processes p on p.id=cp.process_id "
                                "where p.name='Nesting'")).all()
    assert len(owners) == 1 and owners[0][0] is not None      # 5 parts -> one nester, not a scatter


# ----------------------------------------------------------------------------- 3. XP
def xp_of(uid):
    with engine.begin() as c:
        return c.execute(text("select xp from employees where user_id=:u"), {"u": uid}).scalar()


def test_order_xp_is_per_stage_not_per_part_and_not_duplicated(client, H, F, db):
    o, s, comps = mk_order(client, H, F)
    nid, nh = F["w"]["nester_a"]
    N = F["procs"]["Nesting"]
    upd(client, nh, o["id"], N, "start")
    assert xp_of(nid) == 0
    upd(client, nh, o["id"], N, "complete")
    cfg = order_xp.get_config(db)
    expect, _ = order_xp.pool_xp(cfg, 2, 5, 100, 0, True)
    assert xp_of(nid) == expect and 0 < expect < 5 * 2 * 6                  # one milestone, far below 5 x per-part XP
    upd(client, nh, o["id"], N, "complete")                                  # replay / repeat
    upd(client, nh, o["id"], N, "complete", part_ids=[comps[0]["id"]])
    assert xp_of(nid) == expect
    with engine.begin() as c:
        assert c.execute(text("select count(*) from xp_transactions where idempotency_key like 'ordxp:%'")).scalar() == 1
        assert c.execute(text("select coalesce(sum(xp_awarded),0) from production_logs")).scalar() == 0   # no per-part XP
    # re-checking the stage (e.g. after a re-open and re-completion) never pays again
    from app.services import handover
    from app.models import Order, Process
    order, proc = db.get(Order, o["id"]), db.get(Process, N)
    handover.check_stage(db, order, proc, None)
    assert order_xp.award_stage(db, order, proc, 5, None)["awarded"] is False
    db.commit()
    assert xp_of(nid) == expect


def test_xp_size_factor_is_capped():
    cfg = order_xp.validate({})
    assert order_xp.size_factor(1, cfg) == 1.0 and order_xp.size_factor(100, cfg) == 2.0 and order_xp.size_factor(5000, cfg) == 2.0
    one, _ = order_xp.pool_xp(cfg, 2, 1, 10, 0, True)
    hundred, _ = order_xp.pool_xp(cfg, 2, 100, 1000, 0, True)
    assert hundred <= one * 2 + 1
    assert order_xp.split_largest_remainder(10, {1: 1, 2: 1, 3: 1}) == {1: 4, 2: 3, 3: 3}


def test_xp_fair_split_between_contributors(client, H, F):
    o, s, comps = mk_order(client, H, F)
    aid, ah = F["w"]["nester_a"]
    bid, bh = F["w"]["nester_b"]
    N = F["procs"]["Nesting"]
    upd(client, ah, o["id"], N, "complete", part_ids=[c["id"] for c in comps[:3]])       # 10+20+15 = 45 pieces
    upd(client, bh, o["id"], N, "complete")                                              # 25+30 = 55 pieces
    rows = {r["user_id"]: r for r in client.get(f"/orders/{o['id']}/xp", headers=H["admin"]).json()}
    assert set(rows) == {aid, bid} and rows[aid]["pieces"] == 45 and rows[bid]["pieces"] == 55
    assert rows[aid]["xp"] + rows[bid]["xp"] == rows[aid]["details"]["pool"] and rows[bid]["xp"] > rows[aid]["xp"] > 0
    assert xp_of(aid) == rows[aid]["xp"]


def test_no_xp_for_cancelled_orders_or_non_contributors(client, H, F, db):
    from app.models import Order, Process
    o, s, comps = mk_order(client, H, F)
    nid, nh = F["w"]["nester_a"]
    N = F["procs"]["Nesting"]
    upd(client, nh, o["id"], N, "complete", part_ids=[comps[0]["id"]])
    order = db.get(Order, o["id"])
    order.status = "cancelled"
    db.commit()
    assert order_xp.award_stage(db, order, db.get(Process, N), 5, None)["reason"] == "order cancelled"
    assert xp_of(F["w"]["laser_b"][0]) == 0                                     # received notices, did no work


def test_rework_does_not_create_xp(client, H, F):
    o, s, comps = mk_order(client, H, F, qtys=(10,), bending=(False,))
    nid, nh = F["w"]["nester_a"]
    sid = steps(client, H, comps[0]["id"])["Nesting"]["id"]
    client.post(f"/tasks/{sid}/claim", headers=nh)
    r = client.post(f"/tasks/{sid}/progress", headers=nh, json={"completed": 5, "rework": 2})
    assert r.status_code == 200, r.text
    assert xp_of(nid) == 0
    assert any(n["kind"] == "rework_issue" for n in notes(client, H["admin"]))      # issues stay individual and visible


# ----------------------------------------------------------------------------- 4. QR labels
def test_one_label_per_part_not_per_piece_and_stable_identity(client, H, F):
    o, s, comps = mk_order(client, H, F, qtys=(100, 50, 25, 200), bending=(False,) * 4, drawings=["A001", "A002", "A003", "A004"])
    r = client.post(f"/orders/{o['id']}/labels/pdf", headers=H["admin"], json={})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.headers["X-Label-Count"] == "4" and r.headers["X-Labels-Per-Page"] == "10" and r.headers["X-Pages"] == "1"
    assert r.content.startswith(b"%PDF")
    with engine.begin() as c:
        t1 = sorted(x[0] for x in c.execute(text("select token from part_labels")))
    assert len(t1) == 4 and all(len(t) == 20 for t in t1)
    r2 = client.post(f"/orders/{o['id']}/labels/pdf", headers=H["admin"], json={})
    assert r2.headers["X-Labels-Created"] == "0"
    with engine.begin() as c:
        assert sorted(x[0] for x in c.execute(text("select token from part_labels"))) == t1       # regenerate = same identities
        assert c.execute(text("select min(print_count) from part_labels")).scalar() == 2
    o2, _, _ = mk_order(client, H, F, number="FT-2000", qtys=(5,), bending=(False,), drawings=["A001"])
    client.post(f"/orders/{o2['id']}/labels", headers=H["admin"], json={})
    with engine.begin() as c:
        assert c.execute(text("select count(distinct token) from part_labels")).scalar() == 5    # A001 of another order: new identity
    assert client.post(f"/orders/{o['id']}/labels/pdf", headers=H["employee"]).status_code == 403


def test_pdf_page_count_and_grid(client, H, F):
    o, s, comps = mk_order(client, H, F, qtys=(1,) * 23, bending=(False,) * 23, drawings=[f"D{i:03d}" for i in range(23)])
    r = client.post(f"/orders/{o['id']}/labels/pdf", headers=H["admin"], json={})
    assert r.headers["X-Label-Count"] == "23" and r.headers["X-Pages"] == "3"
    import fitz
    doc = fitz.open(stream=r.content, filetype="pdf")
    assert doc.page_count == 3 and abs(doc[0].rect.width - 595.28) < 1 and abs(doc[0].rect.height - 841.89) < 1
    txt = doc[0].get_text()
    assert "ABC INDUSTRIES" in txt and "FT-1025" in txt and "D000" in txt and "DELIVERY" in txt


def test_qr_in_printed_pdf_decodes_to_the_right_part(client, H, F):
    cv2 = pytest.importorskip("cv2")
    import fitz
    import numpy as np
    o, s, comps = mk_order(client, H, F, qtys=(7, 8, 9), bending=(False,) * 3, drawings=["X1", "X2", "X3"])
    r = client.post(f"/orders/{o['id']}/labels/pdf", headers=H["admin"], json={})
    doc = fitz.open(stream=r.content, filetype="pdf")
    page = doc[0]
    for dpi in (300, 150):            # 150 dpi + blur approximates a low-quality print/photo
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, 3)
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        if dpi == 150:
            gray = cv2.GaussianBlur(gray, (3, 3), 0)
        ok, texts, _, _ = cv2.QRCodeDetector().detectAndDecodeMulti(gray)
        got = sorted(t for t in texts if t)
        with engine.begin() as c:
            want = sorted("TANTRA:L:" + x[0] for x in c.execute(text("select token from part_labels where order_id = :o"), {"o": o["id"]}))
        assert got == want, (dpi, got, want)
    code = got[0]
    j = client.get("/scan", params={"code": code}, headers=H["employee"]).json()
    assert j["order"]["order_number"] == "FT-1025" and j["order"]["company"] == "ABC Industries"
    assert j["part"]["quantity"] in (7, 8, 9) and j["inspection"]["status"] == "pending_inspection"
    assert "id" not in code.lower().replace("tantra", "")


def test_scan_unknown_and_legacy_codes(client, H, F):
    o, s, comps = mk_order(client, H, F, qtys=(5,), bending=(False,), drawings=["Z9"])
    assert client.get("/scan", params={"code": "TANTRA:L:AAAAAAAAAAAAAAAAAAAA"}, headers=H["admin"]).status_code == 404
    assert client.get("/scan", params={"code": "garbage"}, headers=H["admin"]).status_code == 422
    assert client.get("/scan", params={"code": f"TANTRA:C:{comps[0]['id']}"}, headers=H["admin"]).status_code == 200   # old stickers work
    assert client.get("/scan", params={"code": "TANTRA:L:AAAAAAAAAAAAAAAAAAAA"}).status_code in (401, 403)


def test_duplicate_drawing_numbers_need_a_decision(client, H, F):
    o, s, comps = mk_order(client, H, F, qtys=(5, 6, 7), bending=(False,) * 3, drawings=["A001", "a-001", "B002"])
    r = client.post(f"/orders/{o['id']}/labels", headers=H["admin"], json={})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "duplicate_drawing_numbers"
    with engine.begin() as c:
        assert c.execute(text("select count(*) from part_labels")).scalar() == 0
    j = client.post(f"/orders/{o['id']}/labels", headers=H["admin"], json={"duplicate_policy": "merge"}).json()
    assert j["labels"] == 2
    tok = None
    with engine.begin() as c:
        rows = c.execute(text("select token, alias_of_id from part_labels order by id")).all()
        assert rows[1][1] is not None                       # second A001 shares the first label
        tok = rows[1][0]
    s2 = client.get("/scan", params={"code": "TANTRA:L:" + tok}, headers=H["admin"]).json()
    assert s2["label"]["shared"] is True


# ----------------------------------------------------------------------------- 5. inspections
def test_inspection_history_is_append_only(client, H, F):
    o, s, comps = mk_order(client, H, F, qtys=(5,), bending=(False,))
    cid = comps[0]["id"]
    assert client.post(f"/components/{cid}/inspections", headers=H["employee"], json={"result": "passed"}).status_code == 403
    assert client.post(f"/components/{cid}/inspections", headers=H["admin"], json={"result": "failed"}).status_code == 422   # needs remarks
    r = client.post(f"/components/{cid}/inspections", headers=H["admin"], json={"result": "failed", "remarks": "burrs on edge"})
    assert r.status_code == 201 and r.json()["status"] == "inspection_failed"
    r = client.post(f"/components/{cid}/inspections", headers=H["admin"],
                    json={"result": "rework_required", "remarks": "x", "rework_instructions": "deburr edge A"})
    assert r.json()["status"] == "rework_required"
    r = client.post(f"/components/{cid}/inspections", headers=H["admin"], json={"result": "passed", "remarks": "ok after rework"})
    h = client.get(f"/components/{cid}/inspections", headers=H["admin"]).json()
    assert h["status"] == "inspection_passed" and [x["result"] for x in h["history"]] == ["failed", "rework_required", "passed"]
    assert h["history"][0]["inspector"] and h["history"][0]["at"]
    with pytest.raises(Exception):
        with engine.begin() as c:
            c.execute(text("update inspections set result='passed' where id=1"))
    assert any(n["kind"] in ("inspection_failed", "rework_issue") for n in notes(client, H["owner"]))
    ov = client.get(f"/orders/{o['id']}/overview", headers=H["admin"]).json()
    assert ov["parts"][0]["inspection_status"] == "inspection_passed"


def test_inspector_by_job_title_and_label(client, H, F):
    p = client.post("/processes", headers=H["owner"], json={"name": "Inspection QC", "default_sequence": 900})
    o, s, comps = mk_order(client, H, F, qtys=(5,), bending=(False,))
    t = client.post("/job-titles", headers=H["admin"], json={"name": "Inspector", "process_ids": []}).json()
    iid, ih = mk_user(client, H, "inspector1", t["id"])
    assert client.post(f"/components/{comps[0]['id']}/inspections", headers=ih, json={"result": "passed"}).status_code == 403
    pid = next(x["id"] for x in client.get("/processes", headers=H["admin"]).json() if x["name"] == "Inspection")
    client.patch(f"/job-titles/{t['id']}", headers=H["admin"], json={"process_ids": [pid]})
    client.post(f"/orders/{o['id']}/labels", headers=H["admin"], json={})
    with engine.begin() as c:
        tok = c.execute(text("select token from part_labels")).scalar()
    assert client.post(f"/labels/{tok}/inspections", headers=ih, json={"result": "passed"}).status_code == 201


# ----------------------------------------------------------------------------- 6. dashboard
def test_order_board_is_order_centred(client, H, F):
    o, s, comps = mk_order(client, H, F, delivery="2026-11-30")
    _, nh = F["w"]["nester_a"]
    N, L = F["procs"]["Nesting"], F["procs"]["Laser Cutting"]
    upd(client, nh, o["id"], N, "complete")
    upd(client, F["w"]["laser_b"][1], o["id"], L, "start")
    b = client.get("/orders/board", headers=H["employee"]).json()
    assert len(b) == 1                                       # one card, not 5 x 5 task cards
    card = b[0]
    st = {x["name"]: x for x in card["stages"]}
    assert card["company"] == "ABC Industries" and card["order_number"] == "FT-1025" and card["total_parts"] == 5
    assert st["Nesting"]["state"] == "completed" and st["Laser Cutting"]["state"] == "in_progress"
    assert st["Bending"]["total"] == 2 and st["Bending"]["state"] == "pending" and st["Buffing"]["total"] == 5
    assert st["Nesting"]["update_mode"] == "whole_order" and st["Bending"]["update_mode"] == "individual"
    assert card["current_stage"] == "Laser Cutting" and "Bending" in card["pending_operations"]
    w = client.get("/workspace/orders", headers=F["w"]["laser_b"][1]).json()
    assert [c["order_number"] for c in w["assigned_to_me"]] == ["FT-1025"]


def test_workload_counts_order_stages_not_parts(client, H, F):
    client.put("/settings/auto-assign", headers=H["admin"], json={"enabled": True})
    uid = F["w"]["nester_a"][0]
    client.put(f"/users/{uid}/preferences", headers=H["admin"], json={"max_active_tasks": 1, "auto_assign_enabled": True})
    client.put(f"/users/{F['w']['nester_b'][0]}/preferences", headers=H["admin"], json={"max_active_tasks": 1, "auto_assign_enabled": False})
    o, s, comps = mk_order(client, H, F)          # 5 nesting parts, cap of 1 per employee: still ONE stage -> all assigned
    with engine.begin() as c:
        n = c.execute(text("select count(*) from component_processes cp join processes p on p.id=cp.process_id "
                           "where p.name='Nesting' and cp.assigned_user_id=:u"), {"u": uid}).scalar()
    assert n == 5


# ----------------------------------------------------------------------------- 7. migration
def test_migration_0016_roundtrip():
    from alembic import command
    from alembic.config import Config
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0015")
    with engine.begin() as c:
        names = {r[0] for r in c.execute(text("select tablename from pg_tables where schemaname='public'"))}
        assert not names & {"order_events", "part_labels", "inspections", "order_xp_awards"}
    command.upgrade(cfg, "head")
    with engine.begin() as c:
        assert c.execute(text("select version_num from alembic_version")).scalar() == __import__("tests.conftest", fromlist=["x"]).alembic_head()


def test_claiming_by_whole_order_respects_max_active_tasks(client, H, F):
    uid, nh = F["w"]["nester_a"]
    client.put(f"/users/{uid}/preferences", headers=H["admin"], json={"max_active_tasks": 1, "auto_assign_enabled": True})
    o1, _, c1 = mk_order(client, H, F)
    o2, _, c2 = mk_order(client, H, F, number="FT-3000")
    N = F["procs"]["Nesting"]
    assert upd(client, nh, o1["id"], N, "start").json()["updated"] == 5            # one order stage = one task, 5 parts claimed
    j = upd(client, nh, o2["id"], N, "start").json()                                # a second order stage would be task number 2
    assert j["updated"] == 0 and j["failed"] == 5 and "maximum" in j["items"][0]["reason"]


def test_migration_0016_upgrades_existing_data_safely(client, H):
    """A v3.1.0 database with data: downgrade to 0015, keep rows, upgrade again -> nothing lost, new columns backfilled."""
    from alembic import command
    from alembic.config import Config
    cfg = Config("alembic.ini")
    procs = {p["name"]: p["id"] for p in client.get("/processes", headers=H["admin"]).json()}
    with engine.begin() as c:
        c.execute(text("update processes set config = '{\"flow\": \"piecewise\"}'::jsonb where name='Laser Cutting'"))
        c.execute(text("insert into drawing_folders (path, is_active) values ('D:\\Factory\\Drawings\\', true)"))
        n_proc = c.execute(text("select count(*) from processes")).scalar()
    command.downgrade(cfg, "0015")
    command.upgrade(cfg, "head")
    with engine.begin() as c:
        assert c.execute(text("select count(*) from processes")).scalar() == n_proc
        modes = dict(c.execute(text("select name, config->>'update_mode' from processes")).all())
        assert modes["Nesting"] == "whole_order" and modes["Laser Cutting"] == "whole_order" and modes["Bending"] == "individual"
        assert c.execute(text("select config->>'flow' from processes where name='Laser Cutting'")).scalar() == "piecewise"   # owner's config kept
        assert c.execute(text("select path_key from drawing_folders")).scalar() == "d:/factory/drawings"
