"""v4.1: the whole Drawing Vault chain a shop floor depends on - approved folder -> scan -> match by drawing number -> link ->
EVERY part of an order opens its own PDF, for the people who work on it (including shared work)."""
import shutil
import fitz
import pytest
from app.services import drawings as svc
from tests.test_integration import setup_factory, steps_of
from tests.test_staff import employee, title
from tests.test_v31_order_flow import F, mk_order  # noqa: F401  (F is a fixture)


def make_pdf(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    d = fitz.open()
    d.new_page().insert_text((72, 72), text)
    d.save(str(path))
    d.close()
    return path


@pytest.fixture()
def lib(client, H, tmp_path, monkeypatch):
    """A library like the factory's: <approved root>/<company>/<product>/<files>, real PDFs, realistic file names."""
    root = tmp_path / "Ref PDF"
    make_pdf(root / "ABC Industries" / "Bracket" / "BR-101 Rev A.pdf", "BR-101 bracket SS304 3 mm")
    make_pdf(root / "ABC Industries" / "Bracket" / "BR-102_RevB.pdf", "BR-102 plate")
    make_pdf(root / "ABC Industries" / "Cover" / "BR-103.pdf", "BR-103 cover")
    make_pdf(root / "ABC Industries" / "Cover" / "BR-105 R2.pdf", "BR-105 lid")
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "drawing_allowed_roots", str(root))
    return root


def register_and_scan(client, H, root):
    r = client.post("/drawings/folders", headers=H["admin"], json={"path": str(root), "label": "Reference drawings"})
    assert r.status_code == 201, r.text
    rep = client.post("/drawings/scan", headers=H["admin"]).json()[0]
    return r.json()["id"], rep


def test_browse_register_scan_and_match_every_part(client, H, lib, F):
    # 1. browsing works only inside the approved root and lists folders, never files
    top = client.get("/drawings/browse", headers=H["admin"]).json()
    assert top["is_root_list"] and top["entries"][0]["path"] == str(lib)
    sub = client.get("/drawings/browse", headers=H["admin"], params={"path": str(lib / "ABC Industries")}).json()
    assert {e["name"] for e in sub["entries"]} == {"Bracket", "Cover"}
    assert client.get("/drawings/browse", headers=H["admin"], params={"path": str(lib.parent)}).status_code == 403   # outside the root
    assert client.get("/drawings/browse", headers=H["admin"], params={"path": str(lib / ".." / "x")}).status_code in (403, 422)
    assert client.get("/drawings/browse", headers=H["employee"]).status_code == 403
    # 2. register + scan indexes every PDF (recursive)
    fid, rep = register_and_scan(client, H, lib)
    names = {f["filename"]: f for f in client.get("/drawings", headers=H["admin"]).json()}
    assert set(names) == {"BR-101 Rev A.pdf", "BR-102_RevB.pdf", "BR-103.pdf", "BR-105 R2.pdf"}
    assert {n: f["drawing_number"] for n, f in names.items()} == {"BR-101 Rev A.pdf": "BR-101", "BR-102_RevB.pdf": "BR-102",
                                                                  "BR-103.pdf": "BR-103", "BR-105 R2.pdf": "BR-105"}
    # 3. an order whose parts are those drawings (+ one with no drawing at all)
    o, s, comps = mk_order(client, H, F, number="ORD-77", qtys=(5, 5, 5, 5, 5), bending=(False,) * 5, company="ABC Industries",
                           drawings=["BR-101", "BR-102", "BR-103", "BR-105", "BR-999"])
    av = client.get(f"/drawings/orders/{o['id']}/availability", headers=H["admin"]).json()
    states = {p["part"]: p["state"] for p in av["parts"]}
    assert states == {"BR-101": "unique_match_available", "BR-102": "unique_match_available", "BR-103": "unique_match_available",
                      "BR-105": "unique_match_available", "BR-999": "no_drawing_found"}, states
    # 4. one click links every CERTAIN match and leaves the rest to a person
    r = client.post(f"/drawings/orders/{o['id']}/link-unique", headers=H["admin"]).json()
    assert len(r["linked"]) == 4 and [x["status"] for x in r["needs_admin_choice"]] == ["no_drawing_found"]
    av = client.get(f"/drawings/orders/{o['id']}/availability", headers=H["admin"]).json()
    assert av["ok"] == 4 and av["problems"] == 1 and "BR-999" in av["warnings"][0]
    # 5. every linked part opens its own, correct PDF (manager)
    for c, num in zip(comps[:4], ("BR-101", "BR-102", "BR-103", "BR-105")):
        f = client.get(f"/drawings/components/{c['id']}/file", headers=H["admin"])
        assert f.status_code == 200 and f.content.startswith(b"%PDF")
        assert num in fitz.open(stream=f.content, filetype="pdf")[0].get_text()
    miss = client.get(f"/drawings/components/{comps[4]['id']}/file", headers=H["admin"])
    assert miss.status_code == 404 and miss.headers["X-Drawing-State"] == "no_drawing_linked"
    return o, comps


def test_workers_open_the_drawing_of_every_task_they_may_work_on_including_shared_work(client, H, lib, F):
    client.put("/settings/auto-assign", headers=H["admin"], json={"enabled": False})
    td = title(client, H, "Nester", ["Nesting"])
    (a_id, ah), (b_id, bh), (c_id, ch_) = (employee(client, H, n, td) for n in ("nest_a", "nest_b", "nest_c"))
    register_and_scan(client, H, lib)
    o, s, comps = mk_order(client, H, F, number="ORD-78", qtys=(5,), bending=(False,), company="ABC Industries", drawings=["BR-101"])
    client.post(f"/drawings/orders/{o['id']}/link-unique", headers=H["admin"])
    cid = comps[0]["id"]
    tid = steps_of(client, H, cid)["Nesting"]["id"]
    url = f"/drawings/components/{cid}/file"
    assert client.get(url, headers=bh).status_code == 200            # open unassigned work: may check the part before taking it
    client.post(f"/tasks/{tid}/claim", headers=ah)                    # A leads the task
    assert client.get(url, headers=ah).status_code == 200
    assert client.get(url, headers=bh).status_code == 200             # B is in the department and the work is shared: must open it
    client.post(f"/tasks/{tid}/join", headers=bh)
    assert client.get(url, headers=bh).status_code == 200
    laser = employee(client, H, "laserguy", title(client, H, "Laser Op", ["Laser Cutting"]))
    assert client.get(url, headers=laser[1]).status_code == 200      # eligible for the part's Laser Cutting stage: it is on their plate
    # "my tasks" lists the drawing state for led AND joined tasks
    mine = {t["step_id"]: t for t in client.get("/drawings/my-tasks", headers=bh).json()}
    assert tid in mine and mine[tid]["drawing_state"] == "ok" and mine[tid]["drawing_number"] == "BR-101"


def test_missing_renamed_and_moved_drawings(client, H, lib, F):
    fid, _ = register_and_scan(client, H, lib)
    o, s, comps = mk_order(client, H, F, number="ORD-79", qtys=(5, 5), bending=(False, False), company="ABC Industries",
                           drawings=["BR-101", "BR-102"])
    client.post(f"/drawings/orders/{o['id']}/link-unique", headers=H["admin"])
    c1, c2 = comps[0]["id"], comps[1]["id"]
    # MOVED + RENAMED on disk: same content, new folder and name -> the link must survive and keep opening the PDF
    new = lib / "ABC Industries" / "Archive" / "Bracket drawing final.pdf"
    new.parent.mkdir(parents=True)
    shutil.move(str(lib / "ABC Industries" / "Bracket" / "BR-101 Rev A.pdf"), str(new))
    rep = client.post("/drawings/scan", headers=H["admin"]).json()[0]
    assert rep.get("moved", rep.get("renamed", 0)) >= 1 or rep.get("moved_renamed", 0) >= 1, rep
    f = client.get(f"/drawings/components/{c1}/file", headers=H["admin"])
    assert f.status_code == 200 and "BR-101" in fitz.open(stream=f.content, filetype="pdf")[0].get_text()
    # DELETED on disk: a plain message for the worker, a 404 with the state header, never a server path
    (lib / "ABC Industries" / "Bracket" / "BR-102_RevB.pdf").unlink()
    client.post("/drawings/scan", headers=H["admin"])
    r = client.get(f"/drawings/components/{c2}/file", headers=H["admin"])
    assert r.status_code == 404 and r.headers["X-Drawing-State"] == "missing_on_server" and str(lib) not in r.text
    av = client.get(f"/drawings/orders/{o['id']}/availability", headers=H["admin"]).json()
    assert {p["part"]: p["state"] for p in av["parts"]}["BR-102"] == "missing_on_server"
    assert client.get(f"/drawings/orders/{o['id']}/availability", headers=H["employee"]).status_code in (200, 403)


def test_colleague_keeps_the_drawing_when_every_stage_of_the_part_is_already_led_by_someone_else(client, H, lib, F, db):
    """The case the V3.0 rule got wrong for shared work: all of a part's open steps are taken, so 'unassigned step' no longer applies."""
    from sqlalchemy import update
    from app.models import ComponentProcess
    from tests.test_integration import mk_worker
    client.put("/settings/auto-assign", headers=H["admin"], json={"enabled": False})
    td = title(client, H, "Nester", ["Nesting"])
    lead_id, _ = employee(client, H, "lead_nest", td)
    colleague = employee(client, H, "colleague_nest", td)
    _, stranger = mk_worker(client, H, "stranger")                        # no job title / department
    register_and_scan(client, H, lib)
    o, s, comps = mk_order(client, H, F, number="ORD-80", qtys=(5,), bending=(False,), company="ABC Industries", drawings=["BR-101"])
    client.post(f"/drawings/orders/{o['id']}/link-unique", headers=H["admin"])
    cid = comps[0]["id"]
    db.execute(update(ComponentProcess).where(ComponentProcess.component_id == cid).values(assigned_user_id=lead_id))
    db.commit()
    url = f"/drawings/components/{cid}/file"
    assert client.get(url, headers=colleague[1]).status_code == 200       # department colleague of a stage on this part (shared work)
    assert client.get(url, headers=stranger).status_code == 403           # nobody's department, not on any task: still refused


# ---- the server must be able to explain what it sees (the 'I set .env but nothing changed' / 'folder shows 0 PDFs' cases)
def test_settings_load_env_by_absolute_path_not_by_working_directory():
    from pathlib import Path
    from app.core.config import ENV_FILE, Settings
    ef = Settings.model_config["env_file"]
    assert Path(ef).is_absolute() and Path(ef) == ENV_FILE and ENV_FILE.name == ".env"
    assert (ENV_FILE.parent / "app" / "main.py").is_file()           # it sits next to the server code, wherever the server is started from


def test_library_status_reports_what_this_server_actually_loaded(client, H, lib, tmp_path):
    cfg = client.get("/drawings/library/status", headers=H["admin"]).json()["config"]
    assert cfg["env_file"].endswith(".env") and isinstance(cfg["env_file_found"], bool)
    assert cfg["roots"] == [{"path": str(lib), "exists": True}] and cfg["raw_value"] == str(lib)
    assert client.get("/drawings/library/status", headers=H["employee"]).status_code == 403
    from app.core.config import get_settings
    get_settings().drawing_allowed_roots = str(tmp_path / "does not exist" / "ref pdf")           # restored by the lib fixture's monkeypatch
    cfg = client.get("/drawings/library/status", headers=H["admin"]).json()["config"]
    assert cfg["roots"][0]["exists"] is False                          # a root that is not on THIS computer is flagged, not hidden


def test_empty_folder_check_says_what_is_inside(client, H, lib, tmp_path):
    only_cad = tmp_path / "Ref PDF" / "cad only"
    only_cad.mkdir(parents=True)
    (only_cad / "part1.dwg").write_bytes(b"x"); (only_cad / "part2.DWG").write_bytes(b"x"); (only_cad / "list.xlsx").write_bytes(b"x")
    fid = client.post("/drawings/folders", headers=H["admin"], json={"path": str(only_cad), "label": "cad"}).json()["id"]
    r = client.post(f"/drawings/folders/{fid}/verify", headers=H["admin"]).json()["access"]
    assert r["state"] == "empty" and r["pdf_count"] == 0
    assert "3 other file(s)" in r["message"] and ".dwg" in r["message"] and "Only .pdf files are indexed" in r["message"]
    nothing = tmp_path / "Ref PDF" / "really empty"
    nothing.mkdir()
    fid2 = client.post("/drawings/folders", headers=H["admin"], json={"path": str(nothing), "label": "none"}).json()["id"]
    r = client.post(f"/drawings/folders/{fid2}/verify", headers=H["admin"]).json()["access"]
    assert r["state"] == "empty" and "completely empty" in r["message"] and "SERVER computer" in r["message"]
    assert str(tmp_path) not in r["message"]


def test_a_removed_folder_can_be_registered_again_and_keeps_its_drawings_and_links(client, H, lib, F):
    fid, _ = register_and_scan(client, H, lib)
    o, s, comps = mk_order(client, H, F, number="ORD-81", qtys=(5,), bending=(False,), company="ABC Industries", drawings=["BR-102"])
    client.post(f"/drawings/orders/{o['id']}/link-unique", headers=H["admin"])
    assert client.delete(f"/drawings/folders/{fid}", headers=H["admin"]).status_code == 204
    top = client.get("/drawings/browse", headers=H["admin"]).json()["entries"][0]
    assert top["registered"] is False                                    # the browser no longer says "already registered"
    r = client.post("/drawings/folders", headers=H["admin"], json={"path": str(lib), "label": "Reference drawings"})
    assert r.status_code == 201 and r.json()["reactivated"] is True and r.json()["id"] == fid and r.json()["is_active"] is True
    assert len(client.get("/drawings/folders", headers=H["admin"]).json()) == 1       # same row, not a duplicate
    assert client.post("/drawings/folders", headers=H["admin"], json={"path": str(lib)}).status_code == 409   # an ACTIVE one still can't be added twice
    f = client.get(f"/drawings/components/{comps[0]['id']}/file", headers=H["admin"])
    assert f.status_code == 200 and f.content.startswith(b"%PDF")                       # the link survived the remove / re-register
