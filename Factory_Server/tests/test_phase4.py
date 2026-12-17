"""v2.1 Phase 4: process templates, order tree/dashboard, QR + scan, drawing viewer pages, rework, System Health,
analytics reports."""
import io
import json
import struct
from datetime import date, timedelta
import fitz
import pytest
from sqlalchemy import text
from app.core.db import SessionLocal
from tests.test_integration import setup_factory, steps_of
from tests.test_staff import employee, procs, title


def png_size(b: bytes):
    assert b[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", b[16:24])


def templates(client, H):
    return {t["name"]: t for t in client.get("/process-templates", headers=H["admin"]).json()}


# ------------------------------------------------------------------------------ process templates
def test_sample_template_seeded(client, H):
    t = templates(client, H)["MS Fabricated Product"]
    assert [s["process"] for s in t["steps"]] == ["Laser Cutting", "Bending", "Welding", "Grinding", "Painting", "Inspection"]
    assert t["steps"][-1]["is_final"] is True
    P = procs(client, H)
    assert {"Welding", "Grinding", "Painting", "Inspection"} <= set(P)
    assert all(P[n]["is_default"] is False for n in ("Welding", "Grinding", "Painting", "Inspection"))   # default workflow unchanged


def test_component_from_template_keeps_own_steps(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    tid = templates(client, H)["MS Fabricated Product"]["id"]
    r = client.post(f"/suborders/{F['sub']['id']}/components", headers=H["admin"], json={
        "name": "Cabinet body", "required_qty": 10, "template_id": tid})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    seq = lambda: [s["process"] for s in sorted(steps_of(client, H, cid).values(), key=lambda s: s["sequence"])]
    assert seq() == ["Laser Cutting", "Bending", "Welding", "Grinding", "Painting", "Inspection"]
    assert [s["process"] for s in sorted(steps_of(client, H, F["comps"][0]["id"]).values(), key=lambda s: s["sequence"])][0] == "Designing"  # default flow untouched
    # editing the template does not touch the component that already used it
    P = procs(client, H)
    t = templates(client, H)["MS Fabricated Product"]
    ids = [P[n]["id"] for n in ("Laser Cutting", "Welding", "Inspection")]
    up = client.patch(f"/process-templates/{t['id']}", headers=H["admin"], json={"process_ids": ids})
    assert up.status_code == 200 and [s["process"] for s in up.json()["steps"]] == ["Laser Cutting", "Welding", "Inspection"]
    assert len(seq()) == 6
    # admin may still add / remove steps on the component itself
    assert client.delete(f"/components/{cid}/workflow/steps/{steps_of(client, H, cid)['Grinding']['id']}", headers=H["admin"]).status_code in (200, 204)
    assert "Grinding" not in seq()
    # unknown / inactive template refused
    bad = client.post(f"/suborders/{F['sub']['id']}/components", headers=H["admin"], json={"name": "x", "required_qty": 1, "template_id": 9999})
    assert bad.status_code == 422
    client.patch(f"/process-templates/{t['id']}", headers=H["admin"], json={"is_active": False})
    assert client.post(f"/suborders/{F['sub']['id']}/components", headers=H["admin"], json={"name": "x", "required_qty": 1, "template_id": t["id"]}).status_code == 422
    assert t["name"] not in templates(client, H)                                                     # hidden from the picker when inactive


def test_template_validation_and_permissions(client, H):
    P = procs(client, H)
    ok = [P["Laser Cutting"]["id"], P["Bending"]["id"], P["Inspection"]["id"]]
    mk = lambda who="admin", **kw: client.post("/process-templates", headers=H[who], json={"name": "T1", "process_ids": ok} | kw)
    assert mk(who="employee").status_code == 403
    r = mk()
    assert r.status_code == 201 and [s["process"] for s in r.json()["steps"]] == ["Laser Cutting", "Bending", "Inspection"]
    assert mk().status_code == 409                                                                   # duplicate name
    assert mk(name="T2", process_ids=[P["Laser Cutting"]["id"], P["Bending"]["id"]]).status_code == 422   # must end in a final stage
    assert mk(name="T3", process_ids=ok + [ok[0]]).status_code == 422
    assert mk(name="T4", process_ids=[99999]).status_code == 422
    assert mk(name="T5", process_ids=[]).status_code == 422
    tid = r.json()["id"]
    assert client.patch(f"/process-templates/{tid}", headers=H["admin"], json={"process_ids": ok[::-1]}).status_code == 422   # reorder -> not final last
    assert client.get("/process-templates", headers=H["employee"]).status_code == 200                # everyone can read the picker


def test_template_applied_to_excel_import(client, H):
    from tests.test_excel import preview, approve, xlsx, row
    tid = templates(client, H)["MS Fabricated Product"]["id"]
    s = preview(client, H, xlsx([row("P1", "Door", 4, "MS", "Standard", 2)]), template_id=tid).json()
    assert approve(client, H, s["id"]).status_code == 200
    with SessionLocal() as db:
        names = [r[0] for r in db.execute(text("select p.name from component_processes cp join processes p on p.id=cp.process_id order by cp.sequence"))]
    assert names == ["Laser Cutting", "Bending", "Welding", "Grinding", "Painting", "Inspection"]


# ------------------------------------------------------------------------------ order tree + dashboard
def test_tree_is_collapsed_searchable_and_filterable(client, H):
    F = setup_factory(client, H, n_components=4, qty=5, sheets=20)
    oid = F["order"]["id"]
    t = client.get(f"/orders/{oid}/tree", headers=H["employee"]).json()                              # employees may read
    assert t["order_number"] == "1001" and len(t["products"]) == 1 and t["products"][0]["component_count"] == 4
    c0 = t["products"][0]["components"][0]
    assert "processes" not in c0 and c0["processes_total"] > 0 and c0["status"] == "pending" and c0["delayed"] is False
    cid = F["comps"][1]["id"]
    ex = client.get(f"/orders/{oid}/tree?expand={cid}", headers=H["admin"]).json()["products"][0]["components"]
    assert "processes" in ex[1] and "processes" not in ex[0]
    for k in ("status", "assigned_to", "required_qty", "completed_qty", "rejected_qty", "pending_qty", "started_at", "completed_at", "notes"):
        assert k in ex[1]["processes"][0], k
    assert len(client.get(f"/orders/{oid}/tree?include_processes=true", headers=H["admin"]).json()["products"][0]["components"][0]["processes"]) > 0
    q = client.get(f"/orders/{oid}/tree?q=bracket 3", headers=H["admin"]).json()["products"][0]["components"]
    assert [c["name"] for c in q] == ["Bracket 3"]
    assert [c["name"] for c in client.get(f"/orders/{oid}/tree?q=DWG-004", headers=H["admin"]).json()["products"][0]["components"]] == ["Bracket 4"]
    assert client.get(f"/orders/{oid}/tree?q=nothing-matches", headers=H["admin"]).json()["products"] == []
    assert client.get(f"/orders/{oid}/tree?status=bogus", headers=H["admin"]).status_code == 422
    assert client.get("/orders/99999/tree", headers=H["admin"]).status_code == 404
    # in progress + completed processes are grouped
    sid = steps_of(client, H, F["comps"][0]["id"])["Designing"]["id"]
    me = client.get("/auth/me", headers=H["admin"]).json()["id"]
    client.post(f"/tasks/{sid}/assign", headers=H["admin"], json={"assignee_id": me})
    assert client.post(f"/tasks/{sid}/progress", headers=H["admin"], json={"completed": 5}).status_code == 200
    g = client.get(f"/orders/{oid}/tree?expand={F['comps'][0]['id']}", headers=H["admin"]).json()["products"][0]["components"][0]
    assert g["status"] == "in_progress" and g["completed_processes_count"] == 1 and g["completed_processes"][0]["process"] == "Designing"
    assert "Designing" not in [p["process"] for p in g["processes"]] and g["processes"][0]["assigned_to"] in (None, "admin")
    assert [c["name"] for c in client.get(f"/orders/{oid}/tree?status=in_progress", headers=H["admin"]).json()["products"][0]["components"]] == ["Bracket 1"]
    assert client.get(f"/orders/{oid}/tree?status=pending", headers=H["admin"]).json()["products"][0]["component_count"] == 3


def test_tree_delayed_and_dashboard(client, H):
    F = setup_factory(client, H, n_components=3, qty=5, sheets=20)
    oid = F["order"]["id"]
    late = F["comps"][0]["id"]
    assert client.patch(f"/components/{late}", headers=H["admin"], json={"delivery_date": str(date.today() - timedelta(days=3))}).status_code == 200
    d = client.get(f"/orders/{oid}/dashboard", headers=H["employee"]).json()
    assert (d["total_products"], d["total_components"], d["pending"], d["in_progress"], d["completed"], d["delayed"]) == (1, 3, 3, 0, 0, 1)
    assert d["required_pieces"] == 15 and d["progress_pct"] == 0.0 and d["material_shortages"] == []
    delayed = client.get(f"/orders/{oid}/tree?status=delayed", headers=H["admin"]).json()["products"][0]["components"]
    assert [c["id"] for c in delayed] == [late] and delayed[0]["delayed"] is True
    # cancelling a component removes it from the totals
    sid = steps_of(client, H, F["comps"][2]["id"])["Designing"]["id"]
    from tests.test_excel import preview, approve  # noqa (import side effects only)
    with SessionLocal() as db:
        db.execute(text("update components set lifecycle='cancelled' where id=:i"), {"i": F["comps"][2]["id"]})
        db.commit()
    d = client.get(f"/orders/{oid}/dashboard", headers=H["admin"]).json()
    assert d["total_components"] == 2 and d["cancelled_components"] == 1 and d["required_pieces"] == 10
    assert client.get("/orders/99999/dashboard", headers=H["admin"]).status_code == 404


def test_dashboard_reports_material_shortage(client, H):
    F = setup_factory(client, H, n_components=2, qty=5, sheets=0)         # no sheets in stock
    d = client.get(f"/orders/{F['order']['id']}/dashboard", headers=H["admin"]).json()
    assert len(d["material_shortages"]) == 2 and d["material_shortages"][0]["status"] == "shortage"
    rep = client.get("/reports/material-shortages", headers=H["admin"]).json()
    assert len(rep["rows"]) == 2 and rep["rows"][0][7] == "Not enough free sheets" and rep["rows"][0][6] > 0


# ------------------------------------------------------------------------------ QR + scan
def test_qr_and_scan(client, H):
    F = setup_factory(client, H, n_components=2, qty=7, sheets=10)
    cid = F["comps"][0]["id"]
    r = client.get(f"/components/{cid}/qr.png", headers=H["employee"])
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    w, h = png_size(r.content)
    assert w == h and w > 100
    assert png_size(client.get(f"/components/{cid}/qr.png?scale=3", headers=H["admin"]).content)[0] < w
    assert client.get("/components/99999/qr.png", headers=H["admin"]).status_code == 404
    s = client.get(f"/scan?code=TANTRA:C:{cid}", headers=H["employee"]).json()
    assert s["qr"] == f"TANTRA:C:{cid}" and s["order"]["order_number"] == "1001" and s["product"]["number"] == "1001-A"
    c = s["component"]
    assert (c["id"], c["required_qty"], c["material"], float(c["thickness_mm"]), c["status"]) == (cid, 7, "SS304", 3.0, "pending")
    assert s["drawing"]["number"] == "DWG-001" and s["drawing"]["files"] == []
    assert [p["process"] for p in s["processes"]][0] == "Designing" and "status" in s["processes"][0]
    assert client.get(f"/components/{cid}/scan", headers=H["admin"]).json()["component"]["id"] == cid
    for bad in ("hello", "TANTRA:X:1", "TANTRA:C:abc", "TANTRA:C:1:2"):
        assert client.get(f"/scan?code={bad}", headers=H["admin"]).status_code == 422
    assert client.get("/scan?code=TANTRA:C:99999", headers=H["admin"]).status_code == 404
    assert client.get(f"/scan?code=TANTRA:C:{cid}").status_code in (401, 403)                        # needs login


# ------------------------------------------------------------------------------ drawing viewer
def make_pdf(pages=3):
    d = fitz.open()
    for i in range(pages):
        pg = d.new_page(width=300, height=200)
        pg.insert_text((40, 80), f"Drawing page {i + 1}")
    return d.tobytes()


def test_drawing_viewer(client, H):
    F = setup_factory(client, H, n_components=1, qty=1, sheets=10)
    cid = F["comps"][0]["id"]
    up = client.post("/attachments", headers=H["admin"], data={"owner_type": "component", "owner_id": cid},
                     files={"file": ("drg_rev_B.pdf", make_pdf(3), "application/pdf")})
    assert up.status_code == 201, up.text
    aid = up.json()["id"]
    info = client.get(f"/drawings/{aid}/info", headers=H["employee"]).json()
    assert info["pages"] == 3 and info["page_sizes"][0] == [300, 200]
    p = client.get(f"/drawings/{aid}/page/2.png", headers=H["employee"])
    assert p.status_code == 200 and png_size(p.content) == (450, 300)                                 # scale 1.5 default
    assert png_size(client.get(f"/drawings/{aid}/page/1.png?scale=3", headers=H["admin"]).content) == (900, 600)
    assert png_size(client.get(f"/drawings/{aid}/page/1.png?rotate=90", headers=H["admin"]).content) == (300, 450)   # rotated
    th = client.get(f"/drawings/{aid}/page/3.png?thumb=true", headers=H["admin"])
    assert png_size(th.content) == (75, 50)                                                           # thumbnail
    assert client.get(f"/drawings/{aid}/page/4.png", headers=H["admin"]).status_code == 404
    assert client.get(f"/drawings/{aid}/page/0.png", headers=H["admin"]).status_code == 404
    assert client.get(f"/drawings/{aid}/page/1.png?rotate=45", headers=H["admin"]).status_code == 422
    assert client.get(f"/drawings/{aid}/page/1.png?scale=9", headers=H["admin"]).status_code == 422
    # revisions: a second file is a second drawing, newest first in the scan
    client.post("/attachments", headers=H["admin"], data={"owner_type": "component", "owner_id": cid},
                files={"file": ("drg_rev_C.pdf", make_pdf(1), "application/pdf")})
    files = client.get(f"/components/{cid}/scan", headers=H["admin"]).json()["drawing"]["files"]
    assert [f["filename"] for f in files] == ["drg_rev_C.pdf", "drg_rev_B.pdf"]
    # DWG cannot be previewed on the server: clear message, file stays downloadable
    dwg = client.post("/attachments", headers=H["admin"], data={"owner_type": "component", "owner_id": cid},
                      files={"file": ("part.dwg", b"AC1015 fake", "application/octet-stream")}).json()["id"]
    r = client.get(f"/drawings/{dwg}/info", headers=H["admin"])
    assert r.status_code == 415 and "converted to PDF" in r.text
    assert client.get(f"/attachments/{dwg}/download", headers=H["admin"]).status_code == 200
    broken = client.post("/attachments", headers=H["admin"], data={"owner_type": "component", "owner_id": cid},
                         files={"file": ("bad.pdf", b"%PDF-not really", "application/pdf")}).json()["id"]
    assert client.get(f"/drawings/{broken}/info", headers=H["admin"]).status_code == 422


# ------------------------------------------------------------------------------ rework + analytics
def test_rework_and_rejection_reports(client, H):
    F = setup_factory(client, H, n_components=2, qty=10, sheets=20)
    uid, eh = employee(client, H, "welder1", title(client, H, "Designer", ["Designing"]))
    sid = steps_of(client, H, F["comps"][0]["id"])["Designing"]["id"]
    client.post(f"/tasks/{sid}/assign", headers=H["admin"], json={"assignee_id": uid})
    r = client.post(f"/tasks/{sid}/progress", headers=eh, json={"completed": 6, "rejected": 2, "rework": 1, "note": "burrs on edge"})
    assert r.status_code == 200, r.text
    rw = client.get("/rework", headers=H["admin"]).json()
    assert len(rw) == 1 and rw[0]["stage"] == "Designing" and rw[0]["rework_qty"] == 1 and rw[0]["rejected_qty"] == 2
    assert rw[0]["reason"] == "burrs on edge" and rw[0]["responsible"]
    assert rw[0]["rework_status"] == "open"
    client.post(f"/tasks/{sid}/progress", headers=eh, json={"rework": -1})
    assert client.get("/rework", headers=H["admin"]).json() == []                                     # resolved -> no longer open
    assert client.get("/rework?open_only=false", headers=H["admin"]).json()[0]["rework_status"] == "closed"
    assert client.get("/rework", headers=H["employee"]).status_code == 200
    rep = client.get("/reports/rejection-report", headers=H["admin"]).json()
    assert len(rep["rows"]) == 1 and rep["rows"][0][5] == 2 and rep["rows"][0][6] == 1 and rep["rows"][0][8] == "burrs on edge"
    ep = client.get("/reports/employee-performance-detail", headers=H["admin"]).json()
    row = next(x for x in ep["rows"] if x[0].lower().startswith("welder1"))
    assert row[4] == 6 and row[5] == 2 and row[6] == 25.0                                             # produced 6, rejected 2 -> 25%
    assert "XP" not in " ".join(ep["columns"])
    dp = client.get("/reports/department-production", headers=H["admin"]).json()
    assert dp["rows"] and sum(x[1] for x in dp["rows"]) == 6
    assert client.get("/reports/rejection-report", headers=H["employee"]).status_code == 403


def test_bottleneck_uses_capacity_not_just_counts(client, H):
    F = setup_factory(client, H, n_components=6, qty=100, sheets=20)
    P = procs(client, H)
    td = title(client, H, "Designer", ["Designing"])
    employee(client, H, "des1", td)
    client.patch(f"/processes/{P['Designing']['id']}", headers=H["owner"], json={"std_minutes_per_piece": 5})
    rep = client.get("/reports/bottlenecks", headers=H["admin"]).json()
    assert rep["columns"][-1] == "Assessment" and "NOT" not in rep["title"]
    rows = {r[0]: r for r in rep["rows"]}
    d = rows["Designing"]
    assert d[1] == 6 and d[2] == 600 and d[3] == 50.0 and d[4] == 1 and d[5] == pytest.approx(6.2, abs=0.1)   # 50h / (1 x 8h)
    assert rows["Nesting"][6] == "No staff linked to this stage" and rows["Nesting"][5] is None
    assert d[6] in ("Potential bottleneck", "Within normal range")
    # add a second designer: the same pending tasks become less of a concern (days of work halves)
    employee(client, H, "des2", td)
    d2 = {r[0]: r for r in client.get("/reports/bottlenecks", headers=H["admin"]).json()["rows"]}["Designing"]
    assert d2[4] == 2 and d2[5] == pytest.approx(d[5] / 2, abs=0.1)


# ------------------------------------------------------------------------------ system health
def test_system_health(client, H, tmp_path, monkeypatch):
    # isolate from the real storage/backups folder (a real install has backups in it)
    import types
    import app.api.insights as insights
    monkeypatch.setattr(insights, "get_settings", lambda: types.SimpleNamespace(storage_dir=str(tmp_path)))
    h = client.get("/system/health", headers=H["owner"])
    assert h.status_code == 200, h.text
    j = h.json()
    assert j["server"]["version"] == "4.3.0" and j["server"]["status"] == "ok"
    assert j["database"]["connected"] is True and j["database"]["response_ms"] >= 0
    assert j["migrations"]["up_to_date"] is True and j["migrations"]["current"] == j["migrations"]["head"] == __import__("tests.conftest", fromlist=["x"]).alembic_head()
    assert j["devices"]["active_sessions"] >= 1 and j["devices"]["sessions"][0]["user"]
    assert j["backup"]["last_backup"] is None and "No backup" in j["backup"]["warning"]
    bdir = tmp_path / "backups"
    bdir.mkdir(parents=True, exist_ok=True)
    (bdir / "factory_test_backup.sql").write_text("x")
    b = client.get("/system/health", headers=H["owner"]).json()["backup"]
    assert b["file"] == "factory_test_backup.sql" and b["warning"] is None and b["count"] == 1
    assert client.get("/system/health", headers=H["admin"]).status_code == 403                       # owner only
    assert client.get("/system/health", headers=H["employee"]).status_code == 403
    assert client.get("/system/health").status_code in (401, 403)
    assert client.get("/health").status_code == 200                                                    # the public liveness probe still works


# ------------------------------------------------------------------------------ owner switch: machine required on machine stages
def test_require_machine_setting(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=20)
    P = procs(client, H)
    client.patch(f"/processes/{P['Designing']['id']}", headers=H["owner"], json={"requires_machine": True})
    sid = steps_of(client, H, F["comps"][0]["id"])["Designing"]["id"]
    me = client.get("/auth/me", headers=H["admin"]).json()["id"]
    client.post(f"/tasks/{sid}/assign", headers=H["admin"], json={"assignee_id": me})
    mine = lambda: next(t for t in client.get("/tasks/mine", headers=H["admin"]).json() if t["task_id"] == sid)
    assert client.get("/settings/require-machine", headers=H["employee"]).json() == {"enabled": False}      # default: old behaviour
    assert mine()["requires_machine"] is True and mine()["machine_required"] is False
    assert client.post(f"/tasks/{sid}/progress", headers=H["admin"], json={"completed": 1}).status_code == 200
    assert client.put("/settings/require-machine", headers=H["admin"], json={"enabled": True}).status_code == 403   # owner only
    assert client.put("/settings/require-machine", headers=H["owner"], json={"enabled": True}).json() == {"enabled": True}
    assert mine()["machine_required"] is True
    r = client.post(f"/tasks/{sid}/progress", headers=H["admin"], json={"completed": 1})
    assert r.status_code == 422 and "Select the machine used for Designing" in r.text
    mid = client.post("/machines", headers=H["admin"], json={"name": "Press 9", "category": "press"}).json()["id"]
    assert client.post(f"/tasks/{sid}/progress", headers=H["admin"], json={"completed": 1, "machine_id": mid}).status_code == 200
    assert client.post(f"/tasks/{sid}/progress", headers=H["admin"], json={"completed": 1}).status_code == 200   # machine now remembered on the task
    assert any(a["action"] == "settings.require_machine" for a in client.get("/audit?action=settings.require_machine", headers=H["owner"]).json())
