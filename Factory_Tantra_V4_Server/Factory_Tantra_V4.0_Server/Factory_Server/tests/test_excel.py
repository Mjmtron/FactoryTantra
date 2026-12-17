"""v2.1 Phase 3: intelligent Excel synchronisation - preview without side effects, stable matching, quantity/material
revision rules, missing components, duplicates/ambiguity, column mapping, revision history, stale-preview guard."""
import io
import json
import pytest
from alembic import command
from alembic.config import Config
from openpyxl import Workbook
from sqlalchemy import text
from app.core.db import SessionLocal, engine
from tests.conftest import login
from tests.test_integration import steps_of

HEAD = ["Order Number", "Sub-order Number", "Part Number", "Part Name", "Description", "Quantity", "Material", "Grade",
        "Thickness", "Sheet Size", "Drawing Number", "Drawing Revision", "Company"]


def row(part, name, qty, mat="SS", grade="304", th=2, size="4 x 8", sub="105-A", order="105", drw="D-1", rev="A", desc="", company="Acme"):
    return [order, sub, part, name, desc, qty, mat, grade, th, size, drw, rev, company]


def xlsx(rows, headers=HEAD):
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def preview(client, H, data, who="admin", name="rev.xlsx", **form):
    # v3.1: a sheet WITHOUT a bending column must be answered explicitly (all / none / manual); these older suites
    # are not about bending, so they choose "manual" (= keep the template's own routing) unless a test says otherwise
    opts = dict(form.pop("options", None) or {})
    opts.setdefault("bending_default", "manual")
    form["options"] = opts
    return client.post("/excel/preview", headers=H[who], files={"file": (name, data)}, data={k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in form.items()})


def approve(client, H, sid, decisions=None, who="admin", note=""):
    return client.post(f"/excel/sessions/{sid}/approve", headers=H[who], json={"decisions": decisions or [], "note": note})


BASE = [row("P001", "Main Body", 10), row("P002", "Side Panel", 20, "SS", "304", 2), row("P003", "Top Cover", 20, "MS", "Standard", 1.5),
        row("P005", "Mounting Bracket", 15, "MS", "Standard", 3)]


def seed_order(client, H, rows=None):
    r = preview(client, H, xlsx(rows or BASE))
    assert r.status_code == 201, r.text
    a = approve(client, H, r.json()["id"])
    assert a.status_code == 200, a.text
    return a.json()


def comps(client, H):
    return {c["name"]: c for c in client.get("/components", headers=H["admin"]).json()} if client.get("/components", headers=H["admin"]).status_code == 200 else {}


def comp_by_part(part):
    with SessionLocal() as db:
        r = db.execute(text("select id, required_qty, material_id, thickness_mm, lifecycle, suborder_id, name from components where part_number=:p"), {"p": part}).first()
    return r


def by_cat(sess):
    out = {}
    for c in sess["changes"]:
        out.setdefault(c["category"], []).append(c)
    return out


# ------------------------------------------------------------------------------ new order + preview side effects
def test_preview_changes_nothing_and_approval_creates_order(client, H):
    data = xlsx(BASE)
    r = preview(client, H, data)
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["status"] == "previewed" and s["summary"]["new"] == 4 and s["summary"]["can_apply"] and s["summary"]["order_exists"] is False
    with SessionLocal() as db:
        assert db.execute(text("select count(*) from orders")).scalar() == 0 and db.execute(text("select count(*) from components")).scalar() == 0
    a = approve(client, H, s["id"], note="first load")
    assert a.status_code == 200 and a.json()["status"] == "applied" and a.json()["revision_no"] == 1
    assert a.json()["summary"]["applied"]["new"] == 4
    with SessionLocal() as db:
        assert db.execute(text("select count(*) from components")).scalar() == 4
        assert db.execute(text("select count(*) from component_processes")).scalar() > 4              # default workflow created
        assert db.execute(text("select count(*) from audit_logs where action='excel.apply'")).scalar() == 1
    p = comp_by_part("P001")
    assert p.required_qty == 10
    assert approve(client, H, s["id"]).status_code == 409                                            # cannot apply twice
    f = client.get(f"/excel/sessions/{s['id']}/file", headers=H["admin"])
    assert f.status_code == 200 and f.content == data                                           # original stored byte-for-byte


# ------------------------------------------------------------------------------ the spec's comparison table
def test_revision_comparison_matches_spec_example(client, H):
    seed_order(client, H)
    ids = {p: comp_by_part(p).id for p in ("P001", "P002", "P003", "P005")}
    rev = [row("P001", "Main Body", 15),                                  # quantity 10 -> 15
           row("P002", "Side Panel", 20, "SS", "316", 3),                 # SS304 2mm -> SS316 3mm
           row("P003", "Top Cover", 20, "MS", "Standard", 1.5),          # unchanged
           row("P004", "Bottom Panel", 12, "MS", "Standard", 2)]         # new; P005 missing
    r = preview(client, H, xlsx(rev))
    assert r.status_code == 201, r.text
    s = r.json()
    cat = by_cat(s)
    assert {c["part_number"] for c in cat["updated"]} == {"P001", "P002"} and [c["part_number"] for c in cat["unchanged"]] == ["P003"]
    assert [c["part_number"] for c in cat["new"]] == ["P004"] and [c["part_number"] for c in cat["missing"]] == ["P005"]
    p1 = next(c for c in cat["updated"] if c["part_number"] == "P001")
    assert p1["diffs"] == {"quantity": {"old": 10, "new": 15}}
    p2 = next(c for c in cat["updated"] if c["part_number"] == "P002")
    assert set(p2["diffs"]) == {"grade", "thickness"} and p2["diffs"]["grade"] == {"old": "SS 304", "new": "SS 316"}
    miss = cat["missing"][0]
    assert miss["warnings"] == ["This component is missing from the uploaded revision. Please review before cancellation."]
    assert miss["options"] == ["keep", "review", "cancel", "move"] and miss["resolution"] == "keep"   # safe default
    sm = s["summary"]
    assert (sm["new"], sm["updated"], sm["unchanged"], sm["missing"], sm["quantity_changes"], sm["grade_changes"], sm["thickness_changes"]) == (1, 2, 1, 1, 1, 1, 1)
    assert sm["material_changes"] == 0 and sm["duplicates"] == 0 and sm["errors"] == 0
    assert comp_by_part("P001").required_qty == 10 and comp_by_part("P004") is None                   # preview wrote nothing
    a = approve(client, H, s["id"])
    assert a.status_code == 200 and a.json()["revision_no"] == 2
    assert comp_by_part("P001").required_qty == 15 and comp_by_part("P004").required_qty == 12
    assert comp_by_part("P005") is not None and comp_by_part("P005").lifecycle == "active"          # never auto-deleted
    assert {p: comp_by_part(p).id for p in ("P001", "P002", "P003", "P005")} == ids                  # internal IDs never change
    rv = client.get(f"/excel/components/{ids['P002']}/revisions", headers=H["admin"]).json()
    assert len(rv) == 1 and rv[0]["before"]["material_id"] is not None and rv[0]["changes"]["thickness"]["old"] == "2.00"
    assert rv[0]["session_id"] == s["id"] and rv[0]["source"] == "excel"
    assert client.get(f"/excel/components/{ids['P003']}/revisions", headers=H["admin"]).json() == []   # unchanged -> no revision


# ------------------------------------------------------------------------------ quantity revisions vs production
def produce(client, H, part, qty):
    c = comp_by_part(part)
    sid = steps_of(client, H, c.id)["Designing"]["id"]
    me = client.get("/auth/me", headers=H["admin"]).json()["id"]
    assert client.post(f"/tasks/{sid}/assign", headers=H["admin"], json={"assignee_id": me}).status_code == 200
    r = client.post(f"/tasks/{sid}/progress", headers=H["admin"], json={"completed": qty})
    assert r.status_code == 200, r.text
    return sid


def step_state(sid):
    with SessionLocal() as db:
        return db.execute(text("select required_qty, completed_qty from component_processes where id=:i"), {"i": sid}).one()


def test_quantity_increase_never_resets_completed(client, H):
    seed_order(client, H, [row("P001", "Main Body", 100)])
    sid = produce(client, H, "P001", 40)
    assert tuple(step_state(sid)) == (100, 40)
    r = preview(client, H, xlsx([row("P001", "Main Body", 150)])).json()
    assert approve(client, H, r["id"]).status_code == 200
    assert tuple(step_state(sid)) == (150, 40)                                                       # 40 done, 110 pending
    assert comp_by_part("P001").required_qty == 150


def test_quantity_below_completed_needs_explicit_decision(client, H):
    seed_order(client, H, [row("P001", "Main Body", 100)])
    sid = produce(client, H, "P001", 40)
    s = preview(client, H, xlsx([row("P001", "Main Body", 30)])).json()
    ch = s["changes"][0]
    assert ch["needs_decision"] and ch["resolution"] == "pending" and ch["options"] == ["set_to_completed", "skip"]
    assert "below the 40" in ch["warnings"][0] and s["summary"]["pending_decisions"] == 1
    bad = approve(client, H, s["id"])
    assert bad.status_code == 422 and "Decisions are required" in bad.text
    assert approve(client, H, s["id"], [{"change_id": ch["id"], "resolution": "apply"}]).status_code == 422     # not an allowed choice
    assert comp_by_part("P001").required_qty == 100 and tuple(step_state(sid)) == (100, 40)                     # still untouched
    ok = approve(client, H, s["id"], [{"change_id": ch["id"], "resolution": "set_to_completed"}])
    assert ok.status_code == 200 and comp_by_part("P001").required_qty == 40 and tuple(step_state(sid)) == (40, 40)
    rv = client.get(f"/excel/components/{comp_by_part('P001').id}/revisions", headers=H["admin"]).json()
    assert rv[0]["changes"]["quantity"]["clamped_from"] == 30                                        # the clamp is on record


def test_skip_keeps_everything(client, H):
    seed_order(client, H, [row("P001", "Main Body", 100)])
    produce(client, H, "P001", 40)
    s = preview(client, H, xlsx([row("P001", "Main Body", 30)])).json()
    ok = approve(client, H, s["id"], [{"change_id": s["changes"][0]["id"], "resolution": "skip"}])
    assert ok.status_code == 200 and comp_by_part("P001").required_qty == 100 and ok.json()["summary"]["applied"]["skipped"] == 1


# ------------------------------------------------------------------------------ material change after manufacturing started
def test_material_change_after_start_requires_approval_and_keeps_history(client, H):
    seed_order(client, H, [row("P001", "Main Body", 50)])
    produce(client, H, "P001", 5)
    s = preview(client, H, xlsx([row("P001", "Main Body", 50, "SS", "316", 2)])).json()
    ch = s["changes"][0]
    assert ch["category"] == "updated" and "grade" in ch["diffs"] and ch["needs_decision"]
    assert "manufacturing has started" in ch["warnings"][0] and "Designing" in ch["warnings"][0] and ch["options"] == ["apply", "skip"]
    assert ch["manufacturing"]["started"] == ["Designing"]
    assert approve(client, H, s["id"]).status_code == 422
    assert approve(client, H, s["id"], [{"change_id": ch["id"], "resolution": "apply"}]).status_code == 200
    rv = client.get(f"/excel/components/{comp_by_part('P001').id}/revisions", headers=H["admin"]).json()[0]
    mats = {m["id"]: m["name"] for m in client.get("/materials", headers=H["owner"]).json()}
    assert mats[rv["before"]["material_id"]] == "SS 304"                                             # old spec preserved
    assert mats[comp_by_part("P001").material_id] == "SS 316"


def test_material_change_before_start_needs_no_extra_decision_but_releases_nothing(client, H):
    seed_order(client, H, [row("P001", "Main Body", 50)])
    s = preview(client, H, xlsx([row("P001", "Main Body", 50, "MS", "Standard", 3)])).json()
    ch = s["changes"][0]
    assert set(ch["diffs"]) == {"material", "thickness"} and not ch["needs_decision"] and ch["resolution"] == "apply"
    assert approve(client, H, s["id"]).status_code == 200


# ------------------------------------------------------------------------------ missing components
def test_missing_component_decisions(client, H):
    seed_order(client, H)
    keep = [row("P001", "Main Body", 10)]
    s = preview(client, H, xlsx(keep)).json()
    miss = {c["part_number"]: c for c in s["changes"] if c["category"] == "missing"}
    assert set(miss) == {"P002", "P003", "P005"}
    with SessionLocal() as db:
        db.execute(text("insert into suborders (order_id, suborder_number, description, priority) select order_id, '105-B', '', 2 from suborders limit 1"))
        db.commit()
        tgt = db.execute(text("select id from suborders where suborder_number='105-B'")).scalar()
    dec = [{"change_id": miss["P002"]["id"], "resolution": "keep"},
           {"change_id": miss["P003"]["id"], "resolution": "review"},
           {"change_id": miss["P005"]["id"], "resolution": "cancel", "reason": ""}]
    assert approve(client, H, s["id"], dec).status_code == 422                                       # cancel needs a reason
    dec[2]["reason"] = "Customer removed the bracket"
    bad_move = [{"change_id": miss["P002"]["id"], "resolution": "move"}]
    assert approve(client, H, s["id"], bad_move).status_code == 422                                  # move needs a target
    dec.append({"change_id": miss["P002"]["id"], "resolution": "move", "target_suborder_id": tgt})
    dec = dec[1:]
    r = approve(client, H, s["id"], dec)
    assert r.status_code == 200, r.text
    assert r.json()["summary"]["applied"] | {} == r.json()["summary"]["applied"]
    assert comp_by_part("P003").lifecycle == "review"
    c5 = comp_by_part("P005")
    assert c5 is not None and c5.lifecycle == "cancelled"                                            # kept in the database, never deleted
    assert comp_by_part("P002").suborder_id == tgt and comp_by_part("P002").lifecycle == "active"
    with SessionLocal() as db:
        st = db.execute(text("select distinct status, is_enabled from component_processes where component_id=:c"), {"c": c5.id}).all()
        assert [tuple(x) for x in st] == [("cancelled", False)]                                       # open steps cancelled
        assert db.execute(text("select count(*) from audit_logs where action='component.cancel'")).scalar() == 1
        assert db.execute(text("select count(*) from component_revisions where component_id=:c"), {"c": c5.id}).scalar() == 1


def test_cancelled_components_do_not_block_order_completion_and_reappear_safely(client, H):
    seed_order(client, H, [row("P001", "Main Body", 10), row("P002", "Side Panel", 5)])
    s = preview(client, H, xlsx([row("P001", "Main Body", 10)])).json()
    ch = next(c for c in s["changes"] if c["category"] == "missing")
    approve(client, H, s["id"], [{"change_id": ch["id"], "resolution": "cancel", "reason": "dropped"}])
    s2 = preview(client, H, xlsx([row("P001", "Main Body", 10), row("P002", "Side Panel", 5)])).json()   # customer re-adds it
    c2 = next(c for c in s2["changes"] if c["part_number"] == "P002")
    assert c2["category"] == "ambiguous" and c2["options"] == ["skip", "reactivate"]                  # never silently reused
    assert approve(client, H, s2["id"]).status_code == 422
    assert approve(client, H, s2["id"], [{"change_id": c2["id"], "resolution": "reactivate"}]).status_code == 200
    assert comp_by_part("P002").lifecycle == "active"


# ------------------------------------------------------------------------------ matching safety
def test_matching_never_uses_similar_names(client, H):
    seed_order(client, H, [row("P001", "Main Body", 10)])
    # same name but different part number -> a NEW component (part number is the identity), not a merge
    s = preview(client, H, xlsx([row("P001", "Main Body", 10), row("P999", "Main Body ", 4)])).json()
    cat = by_cat(s)
    assert [c["part_number"] for c in cat["new"]] == ["P999"] and [c["part_number"] for c in cat["unchanged"]] == ["P001"]
    # no part number and the same name exists -> ambiguous, human decides
    s = preview(client, H, xlsx([row("", "main body", 4)])).json()
    amb = s["changes"][0]
    assert amb["category"] == "ambiguous" and amb["needs_decision"] and "new" in amb["options"] and "skip" in amb["options"]
    assert any(o.startswith("link:") for o in amb["options"]) and "Name alone is never used" in amb["warnings"][0]
    assert approve(client, H, s["id"]).status_code == 422
    r = approve(client, H, s["id"], [{"change_id": amb["id"], "resolution": "new"}])
    assert r.status_code == 200 and r.json()["summary"]["applied"]["new"] == 1
    # link to the existing component and update it
    s = preview(client, H, xlsx([row("", "main body", 77)])).json()
    amb = s["changes"][0]
    link = next(o for o in amb["options"] if o.startswith("link:"))
    # (two components named 'Main Body' now exist -> two link choices)
    assert len([o for o in amb["options"] if o.startswith("link:")]) == 2
    cid = int(link.split(":")[1])
    assert approve(client, H, s["id"], [{"change_id": amb["id"], "resolution": link}]).status_code == 200
    with SessionLocal() as db:
        assert db.execute(text("select required_qty from components where id=:i"), {"i": cid}).scalar() == 77


def test_duplicates_block_and_component_id_is_stable(client, H):
    seed_order(client, H, [row("P001", "Main Body", 10), row("P002", "Side", 5)])
    s = preview(client, H, xlsx([row("P001", "Main Body", 10), row("P001", "Main Body copy", 12)])).json()
    assert s["summary"]["duplicates"] == 1 and not s["summary"]["can_apply"]
    assert [c["category"] for c in s["changes"] if c["row"] == 3] == ["duplicate"] and "Duplicate of Excel row 2" in s["changes"][1]["errors"][0]
    r = approve(client, H, s["id"])
    assert r.status_code == 422 and "errors or duplicate" in r.text
    # internal Component ID beats a changed part number
    cid = comp_by_part("P001").id
    hdr = HEAD + ["Component ID"]
    d = xlsx([row("P001-NEW", "Main Body", 10) + [cid], row("P002", "Side", 5) + [None]], hdr)
    s = preview(client, H, d).json()
    ch = next(c for c in s["changes"] if c["component_id"] == cid)
    assert ch["category"] == "updated" and ch["diffs"] == {"part_number": {"old": "P001", "new": "P001-NEW"}}
    assert approve(client, H, s["id"]).status_code == 200 and comp_by_part("P001-NEW").id == cid
    bad = preview(client, H, xlsx([row("X", "n", 1) + [999999]], hdr)).json()
    assert bad["changes"][0]["category"] == "error" and "does not exist in order 105" in bad["changes"][0]["errors"][0]


def test_part_number_in_other_suborder_is_ambiguous_not_moved(client, H):
    seed_order(client, H, [row("P001", "Main Body", 10)])
    s = preview(client, H, xlsx([row("P001", "Main Body", 10, sub="105-B")])).json()
    ch = s["changes"][0]
    assert ch["category"] == "ambiguous" and "exists in sub-order 105-A" in ch["warnings"][0] and "new" in ch["options"]


# ------------------------------------------------------------------------------ validation
def test_row_validation_errors_are_reported_per_row(client, H):
    bad = [row("A1", "Ok part", 5), row("A2", "Bad qty", 2.5), row("A3", "Unknown mat", 5, "Titanium", "5"), row("A4", "Thick", 5, "Copper", "Standard", 9),
           row("A5", "Size", 5, size="banana"), row("A6", "Grade missing", 5, "SS", "")]
    s = preview(client, H, xlsx(bad)).json()
    errs = {c["part_number"]: c["errors"][0] for c in s["changes"] if c["category"] == "error"}
    assert "whole number" in errs["A2"] and "unknown material" in errs["A3"].lower() and "between 0.50 and 6.00" in errs["A4"]
    assert "unreadable sheet size" in errs["A5"] and "grade required for SS" in errs["A6"]
    assert s["summary"]["errors"] == 5 and not s["summary"]["can_apply"] and approve(client, H, s["id"]).status_code == 422
    with SessionLocal() as db:
        assert db.execute(text("select count(*) from orders")).scalar() == 0


def test_file_level_validation(client, H):
    assert preview(client, H, xlsx([row("A", "n", 1)], ["Foo", "Bar"])).status_code == 422             # required columns missing
    two = preview(client, H, xlsx([row("A", "n", 1), row("B", "m", 1, order="106", sub="106-A")])).json()
    assert two["summary"]["file_errors"] and not two["summary"]["can_apply"] and "exactly one Order Number" in two["summary"]["file_errors"][0]
    nocomp = preview(client, H, xlsx([row("A", "n", 1, company="")])).json()
    assert "does not exist" in nocomp["summary"]["file_errors"][0] and not nocomp["summary"]["can_apply"]
    assert preview(client, H, b"not a spreadsheet", name="x.xlsx").status_code == 422
    assert preview(client, H, b"x", name="x.pdf").status_code == 415
    assert preview(client, H, xlsx([]), ).status_code == 422                                           # header only


def test_xls_csv_and_sheet_sizes(client, H):
    import xlwt
    wb = xlwt.Workbook()
    ws = wb.add_sheet("s")
    for c, h in enumerate(HEAD):
        ws.write(0, c, h)
    for c, v in enumerate(row("P1", "Old format", 5, size="5x10")):
        ws.write(1, c, v)
    for c, v in enumerate(row("P2", "Custom", 3, "MS", "Standard", 2, size="1000 x 2000", order="105")):
        ws.write(2, c, v)
    b = io.BytesIO()
    wb.save(b)
    s = preview(client, H, b.getvalue(), name="legacy.xls").json()
    assert s["summary"]["new"] == 2 and s["summary"]["errors"] == 0, s["summary"]
    assert approve(client, H, s["id"]).status_code == 200
    with SessionLocal() as db:
        got = {r[0]: (float(r[1]), float(r[2])) for r in db.execute(text("select part_number, sheet_length_mm, sheet_width_mm from components"))}
    assert got == {"P1": (3048.0, 1524.0), "P2": (2000.0, 1000.0)}                                    # feet and mm both stored as mm
    csvdata = ("Order Number,Sub-order Number,Part Name,Quantity\n106,106-A,Csv part,4\n").encode()
    r = preview(client, H, csvdata, name="x.csv", company_id=client.post("/companies", headers=H["admin"], json={"name": "CsvCo"}).json()["id"])
    assert r.status_code == 201 and r.json()["summary"]["new"] == 1 and r.json()["summary"]["can_apply"], r.text


def test_column_mapping_for_other_customer_formats(client, H):
    hdr = ["PO No", "Lot", "Cust Part No", "Item", "Qty", "Mat", "Thk", "Drg", "Rev", "Customer"]
    data = xlsx([["105", "105-A", "C-1", "Bracket", 8, "MS", 3, "DRG-9", "C", "Acme"]], hdr)
    ins = client.post("/excel/inspect", headers=H["admin"], files={"file": ("c.xlsx", data)}).json()
    sm = ins["suggested_mapping"]
    assert sm["order_number"] == "PO No" and sm["suborder_number"] == "Lot" and sm["part_number"] == "Cust Part No" and sm["quantity"] == "Qty"
    assert sm["drawing_number"] == "Drg" and sm["drawing_revision"] == "Rev" and sm["company"] == "Customer" and ins["unmapped_required"] == []
    s = preview(client, H, data, mapping=sm).json()
    assert s["summary"]["new"] == 1 and s["summary"]["errors"] == 0, s
    # material 'MS' without grade resolves to the only MS grade; mapping to a header that is not in the file is rejected
    assert preview(client, H, data, mapping={**sm, "quantity": "Nope"}).status_code == 422
    # not mappable automatically -> reported, admin maps by hand
    odd = xlsx([["105", "105-A", "x", 4]], ["Ref", "Group", "Thing", "Count"])
    ins = client.post("/excel/inspect", headers=H["admin"], files={"file": ("o.xlsx", odd)}).json()
    assert set(ins["unmapped_required"]) == {"order_number", "suborder_number", "part_name", "quantity"}
    man = {"order_number": "Ref", "suborder_number": "Group", "part_name": "Thing", "quantity": "Count", "company": None}
    r = preview(client, H, odd, mapping=man, company_id=client.post("/companies", headers=H["admin"], json={"name": "ManCo"}).json()["id"])
    assert r.status_code == 201 and r.json()["summary"]["new"] == 1


# ------------------------------------------------------------------------------ stale guard / permissions / history
def test_stale_preview_is_refused(client, H):
    seed_order(client, H, [row("P001", "Main Body", 10)])
    s = preview(client, H, xlsx([row("P001", "Main Body", 15)])).json()
    cid = comp_by_part("P001").id
    assert client.patch(f"/components/{cid}", headers=H["admin"], json={"required_qty": 12}).status_code == 200
    r = approve(client, H, s["id"])
    assert r.status_code == 409 and "changed after the preview" in r.text
    assert comp_by_part("P001").required_qty == 12                                                    # all-or-nothing: nothing was applied
    assert client.get(f"/excel/sessions/{s['id']}", headers=H["admin"]).json()["status"] == "previewed"


def test_reject_permissions_history_and_compare(client, H):
    first = seed_order(client, H)
    s = preview(client, H, xlsx(BASE + [row("P009", "Extra", 3)])).json()
    rj = client.post(f"/excel/sessions/{s['id']}/reject", headers=H["admin"], json={"note": "wrong file"})
    assert rj.status_code == 200 and rj.json()["status"] == "rejected" and rj.json()["decision_note"] == "wrong file"
    assert approve(client, H, s["id"]).status_code == 409 and comp_by_part("P009") is None
    s2 = preview(client, H, xlsx([row("P001", "Main Body", 15)] + BASE[1:] + [row("P004", "New one", 2)])).json()
    approve(client, H, s2["id"])
    hist = client.get("/excel/sessions?order_number=105", headers=H["admin"]).json()
    assert [(h["revision_no"], h["status"]) for h in hist] == [(2, "applied"), (None, "rejected"), (1, "applied")]
    assert hist[0]["uploaded_by"] is not None and hist[0]["decided_at"] and hist[1]["rows_rejected"] == 0
    cmp = client.get(f"/excel/compare?a={first['id']}&b={s2['id']}", headers=H["admin"]).json()
    assert [r["part_number"] for r in cmp["added"]] == ["P004"] and cmp["removed"] == []
    assert cmp["changed"][0]["part_number"] == "P001" and cmp["changed"][0]["changes"]["qty"] == {"from": 10, "to": 15} and cmp["unchanged"] == 3
    other = preview(client, H, xlsx([row("Z", "z", 1, order="900", sub="900-A")])).json()
    assert client.get(f"/excel/compare?a={first['id']}&b={other['id']}", headers=H["admin"]).status_code == 422
    # employees can do none of it
    assert client.get("/excel/template", headers=H["employee"]).status_code == 403
    assert preview(client, H, xlsx(BASE), who="employee").status_code == 403
    assert client.get(f"/excel/sessions/{s['id']}", headers=H["employee"]).status_code == 403
    assert approve(client, H, s2["id"], who="employee").status_code == 403
    t = client.get("/excel/template", headers=H["admin"])
    assert t.status_code == 200 and t.content[:2] == b"PK"


def test_identical_reupload_is_all_unchanged(client, H):
    seed_order(client, H)
    s = preview(client, H, xlsx(BASE)).json()
    assert s["summary"]["unchanged"] == 4 and s["summary"]["updated"] == 0 and s["summary"]["new"] == 0 and s["summary"]["missing"] == 0
    r = approve(client, H, s["id"])
    assert r.status_code == 200 and r.json()["summary"]["applied"]["unchanged"] == 4


def test_concurrent_approvals_apply_once(client, H):
    from concurrent.futures import ThreadPoolExecutor
    seed_order(client, H, [row("P001", "Main Body", 10)])
    s = preview(client, H, xlsx([row("P001", "Main Body", 15), row("P002", "New", 3)])).json()
    with ThreadPoolExecutor(4) as ex:
        codes = list(ex.map(lambda _: approve(client, H, s["id"]).status_code, range(4)))
    assert sorted(codes) == [200, 409, 409, 409], codes
    with SessionLocal() as db:
        assert db.execute(text("select count(*) from components where part_number='P002'")).scalar() == 1
        assert db.execute(text("select count(*) from component_revisions")).scalar() == 1


# ------------------------------------------------------------------------------ migration 0006
def test_migration_0006_keeps_existing_components():
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0005")
    try:
        with engine.begin() as c:
            c.execute(text("insert into companies (id,name,contact_person,contact_details,address,notes,is_active) values (1,'Old Co','','','','',true)"))
            c.execute(text("insert into orders (id,order_number,company_id,category,description,status,priority) values (1,'77',1,'','','open',2)"))
            c.execute(text("insert into suborders (id,order_id,suborder_number,description,priority) values (1,1,'77-A','',2)"))
            c.execute(text("insert into components (id,suborder_id,name,drawing_number,required_qty,completed_qty,rejected_qty,rework_qty,written_off_qty,priority) "
                           "values (5,1,'Legacy bracket','DWG-1',30,12,1,0,0,2)"))
        command.upgrade(cfg, "head")
        with engine.begin() as c:
            r = c.execute(text("select id,name,required_qty,completed_qty,part_number,drawing_revision,lifecycle,sheet_length_mm from components")).one()
            assert tuple(r) == (5, "Legacy bracket", 30, 12, "", "", "active", None)
            c.execute(text("insert into components (suborder_id,name,drawing_number,required_qty,completed_qty,rejected_qty,rework_qty,written_off_qty,priority) values (1,'a','',1,0,0,0,0,2)"))   # empty part numbers may repeat
            c.execute(text("insert into components (suborder_id,name,drawing_number,required_qty,completed_qty,rejected_qty,rework_qty,written_off_qty,priority) values (1,'b','',1,0,0,0,0,2)"))
    finally:
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")


# ------------------------------------------------------------------------------ in-app bulk editor
def test_bulk_editor_preview_apply_and_rules(client, H):
    seed_order(client, H, [row("P001", "Main Body", 100), row("P002", "Side", 20), row("P003", "Top", 20, "MS", "Standard", 3)])
    ids = [comp_by_part(p).id for p in ("P001", "P002", "P003")]
    ms = next(m["id"] for m in client.get("/materials", headers=H["owner"]).json() if m["name"] == "MS")
    prev = client.post("/bulk-edit/preview", headers=H["admin"], json={"component_ids": ids, "changes": {"quantity": 20}}).json()
    assert prev["affected"] == 1 and prev["unchanged"] == 2 and prev["items"][0]["diffs"] == {"quantity": {"old": 100, "new": 20}}
    assert comp_by_part("P001").required_qty == 100                                                  # preview writes nothing
    # shared edit of material + thickness + sheet size on all three
    body = {"component_ids": ids, "changes": {"material_id": ms, "thickness_mm": 2.5, "sheet_size_id": next(
        s["id"] for s in client.get("/sheet-sizes", headers=H["admin"]).json() if s["name"] == "5 x 10 ft")}}
    prev = client.post("/bulk-edit/preview", headers=H["admin"], json=body).json()
    assert prev["affected"] == 3 and not prev["pending_decisions"] and set(prev["items"][0]["diffs"]) == {"material", "thickness", "sheet_size"}
    r = client.post("/bulk-edit/apply", headers=H["admin"], json=body)
    assert r.status_code == 200 and r.json()["changed"] == 3, r.text
    with SessionLocal() as db:
        rows = db.execute(text("select material_id, thickness_mm, sheet_length_mm, sheet_width_mm from components order by id")).all()
        assert {(a, float(b), float(c), float(d)) for a, b, c, d in rows} == {(ms, 2.5, 3048.0, 1524.0)}
        assert db.execute(text("select count(*) from component_revisions where source='bulk_edit'")).scalar() == 3
    assert client.post("/bulk-edit/apply", headers=H["admin"], json=body).json()["changed"] == 0     # idempotent


def test_bulk_editor_enforces_production_rules_and_validation(client, H):
    seed_order(client, H, [row("P001", "Main Body", 100), row("P002", "Side", 20)])
    produce(client, H, "P001", 40)
    ids = [comp_by_part("P001").id, comp_by_part("P002").id]
    q = {"component_ids": ids, "changes": {"quantity": 30}}
    prev = client.post("/bulk-edit/preview", headers=H["admin"], json=q).json()
    item = next(i for i in prev["items"] if i["part_number"] == "P001")
    assert item["needs_decision"] and item["options"] == ["set_to_completed", "skip"] and prev["pending_decisions"] == 1
    bad = client.post("/bulk-edit/apply", headers=H["admin"], json=q)
    assert bad.status_code == 422 and "decision is required" in bad.text
    assert comp_by_part("P002").required_qty == 20                                                    # all-or-nothing: P002 untouched too
    ok = client.post("/bulk-edit/apply", headers=H["admin"], json={**q, "decisions": {str(ids[0]): "set_to_completed"}})
    assert ok.status_code == 200 and comp_by_part("P001").required_qty == 40 and comp_by_part("P002").required_qty == 30
    # validation
    bad_t = client.post("/bulk-edit/preview", headers=H["admin"], json={"component_ids": ids, "changes": {"thickness_mm": 99}})
    assert bad_t.status_code == 422
    assert client.post("/bulk-edit/preview", headers=H["admin"], json={"component_ids": ids, "changes": {}}).status_code == 422
    assert client.post("/bulk-edit/preview", headers=H["admin"], json={"component_ids": [], "changes": {"quantity": 1}}).status_code == 422
    assert client.post("/bulk-edit/preview", headers=H["admin"], json={"component_ids": [999999], "changes": {"quantity": 1}}).status_code == 404
    assert client.post("/bulk-edit/preview", headers=H["admin"], json={"component_ids": ids, "changes": {"quantity": 0}}).status_code == 422
    assert client.post("/bulk-edit/preview", headers=H["employee"], json={"component_ids": ids, "changes": {"quantity": 5}}).status_code == 403
    assert client.post("/bulk-edit/apply", headers=H["employee"], json={"component_ids": ids, "changes": {"quantity": 5}}).status_code == 403
    # a material change on the component whose production started needs approval
    cm = next(m["id"] for m in client.get("/materials", headers=H["owner"]).json() if m["name"] == "SS 316")
    spec = {"component_ids": ids, "changes": {"material_id": cm}}
    p = client.post("/bulk-edit/preview", headers=H["admin"], json=spec).json()
    assert [i["needs_decision"] for i in p["items"]] == [True, False]
    assert client.post("/bulk-edit/apply", headers=H["admin"], json=spec).status_code == 422
    assert client.post("/bulk-edit/apply", headers=H["admin"], json={**spec, "decisions": {str(ids[0]): "apply"}}).status_code == 200


# ------------------------------------------------------------------------------ real customer annexure layout
ANNEX_HEAD = ["SL No", "Description", "MOC", "Drawing No", "Qty", "UOM", "Remark"]
ANNEX = [(1, "Groundfos Cover (UPS 25-100-180)", "SS304", "300.013.01.195", 1),
         (2, "Groundfos Cover (UPS 50-120-2F280)", "SS304", "300.013.01.196", 2),
         (3, "Groundfos Pump Cover_UPS 32-1202 F220", "SS304", "300.013.01.197", 2),
         (4, "HE Cover-01_CB60-100L", "SS304", "9082A.401.001.134A", 2),
         (5, "HE Cover-02_CB60-100L", "SS304", "9082A.401.001.134B", 2),
         (17, "25L WFI and Steam Sampling Tray", "SS304", "9082B.401.001.122", 1),
         (18, "500L_WFI and Steam Sampling Tray", "SS304", "9082B.401.001.124", 1),
         (15, "Vessel Align Support Plate", "SS304", "9082C.401.002.122", 3)]


def annexure(rows=ANNEX):
    """Title lines above the table, no order / sub-order / thickness / part-number columns - as on the customer's sheet."""
    wb = Workbook()
    ws = wb.active
    ws.append(["Project : 9082", None, None, "Annexure : F-528/26-27", None, None, "Date :03-11-26"])
    ws.append([])
    ws.append([])
    ws.append(ANNEX_HEAD)
    for sl, desc, moc, drg, q in rows:
        ws.append([sl, desc, moc, drg, q, "No's", "No.04 Finish"])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def test_customer_annexure_layout(client, H):
    data = annexure()
    ins = client.post("/excel/inspect", headers=H["admin"], files={"file": ("annexure.xlsx", data)}).json()
    assert ins["header_row"] == 4 and ins["sheet_info"]["project"] == "9082" and ins["sheet_info"]["annexure"] == "F-528/26-27"
    assert ins["suggested_order_number"] == "9082" and ins["identity"] == "drawing_number"
    m = ins["suggested_mapping"]
    assert (m["part_name"], m["material"], m["drawing_number"], m["quantity"], m["description"]) == ("Description", "MOC", "Drawing No", "Qty", "Remark")
    assert ins["unmapped_required"] == []
    co = client.post("/companies", headers=H["admin"], json={"name": "Customer Ltd"}).json()["id"]
    r = preview(client, H, data, name="annexure.xlsx", company_id=co)
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["order_number"] == "9082" and s["summary"]["new"] == 8 and s["summary"]["errors"] == 0 and s["summary"]["can_apply"]
    assert s["options"]["order_from"] == "sheet header" and s["options"]["sheet_info"]["date"] == "03-11-26"
    assert all("No thickness given" in c["warnings"][0] for c in s["changes"])          # sheet has no thickness: flagged, not blocked
    assert approve(client, H, s["id"]).status_code == 200
    with SessionLocal() as db:
        rows = db.execute(text("select c.name, c.part_number, c.drawing_number, c.description, c.required_qty, m.name, s.suborder_number, o.order_number "
                               "from components c join materials m on m.id=c.material_id join suborders s on s.id=c.suborder_id join orders o on o.id=s.order_id "
                               "order by c.id")).all()
    assert len(rows) == 8 and rows[0] == ("Groundfos Cover (UPS 25-100-180)", "300.013.01.195", "300.013.01.195", "No.04 Finish", 1, "SS 304", "9082-1", "9082")
    assert {r[1] for r in rows} == {r[3] for r in ANNEX}                                  # drawing numbers incl. the A/B suffixes stay distinct
    # the customer re-issues the annexure: one quantity changed, one line dropped, nothing else touched
    rev = [(sl, d, mo, drg, 5 if drg == "300.013.01.196" else q) for sl, d, mo, drg, q in ANNEX if drg != "9082C.401.002.122"]
    s2 = preview(client, H, annexure(rev), name="annexure_rev2.xlsx").json()            # order already exists: no company needed
    cat = by_cat(s2)
    assert s2["summary"]["updated"] == 1 and cat["updated"][0]["part_number"] == "300.013.01.196" and cat["updated"][0]["diffs"] == {"quantity": {"old": 2, "new": 5}}
    assert s2["summary"]["unchanged"] == 6 and [c["part_number"] for c in cat["missing"]] == ["9082C.401.002.122"]
    assert approve(client, H, s2["id"]).status_code == 200 and comp_by_part("300.013.01.196").required_qty == 5
    assert comp_by_part("9082C.401.002.122").lifecycle == "active"


def test_order_number_typed_in_when_sheet_has_none(client, H):
    wb = Workbook()
    ws = wb.active
    ws.append(ANNEX_HEAD)                                   # no title lines at all
    ws.append([1, "Plate", "SS304", "D-1", 4, "No's", ""])
    b = io.BytesIO()
    wb.save(b)
    data = b.getvalue()
    co = client.post("/companies", headers=H["admin"], json={"name": "NoMeta Co"}).json()["id"]
    bad = preview(client, H, data, company_id=co)
    assert bad.status_code == 422 and "Order Number" in bad.text and "type it into the Order Number field" in bad.text
    ok = preview(client, H, data, company_id=co, order_number="4455", default_suborder="4455-X").json()
    assert ok["summary"]["can_apply"] and ok["order_number"] == "4455" and ok["options"]["order_from"] == "form"
    approve(client, H, ok["id"])
    with SessionLocal() as db:
        assert db.execute(text("select s.suborder_number from suborders s")).scalar() == "4455-X"


def test_table_only_sheet_order_chosen_at_upload(client, H):
    """The customer's file is ONLY the table (header on row 1, no title lines, no handwriting)."""
    def table_only(rows):
        wb = Workbook()
        ws = wb.active
        ws.append(ANNEX_HEAD)
        for sl, d, mo, drg, q in rows:
            ws.append([sl, d, mo, drg, q, "No's", "No.04 Finish"])
        b = io.BytesIO()
        wb.save(b)
        return b.getvalue()
    co = client.post("/companies", headers=H["admin"], json={"name": "Customer Ltd"}).json()["id"]
    first = preview(client, H, table_only(ANNEX), company_id=co, order_number="9082")        # new order: number typed once
    assert first.status_code == 201 and first.json()["summary"]["new"] == 8 and first.json()["options"]["order_from"] == "form"
    approve(client, H, first.json()["id"])
    oid = client.get("/excel/sessions?order_number=9082", headers=H["admin"]).json()[0]["order_id"]
    rev = [(sl, d, mo, drg, 3 if sl == 1 else q) for sl, d, mo, drg, q in ANNEX]
    s2 = preview(client, H, table_only(rev), order_id=oid)                                   # revision: pick the order, nothing to retype
    assert s2.status_code == 201 and s2.json()["order_number"] == "9082"
    assert s2.json()["summary"]["updated"] == 1 and s2.json()["summary"]["unchanged"] == 7
    assert preview(client, H, table_only(rev), order_id=oid, order_number="1234").status_code == 422   # contradictory input refused
    assert preview(client, H, table_only(rev), order_id=99999).status_code == 404
    assert approve(client, H, s2.json()["id"]).status_code == 200 and comp_by_part("300.013.01.195").required_qty == 3
