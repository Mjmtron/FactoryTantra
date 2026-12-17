"""v3.0 Drawing Vault: indexing, change detection, safe linking, worker access, missing-file messages."""
import hashlib
import shutil
import fitz
import pytest
from sqlalchemy import select
from app.models import Component, DrawingFile
from app.services import drawings as svc
from tests.test_integration import mk_worker, setup_factory, steps_of


def make_pdf(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    d = fitz.open()
    d.new_page().insert_text((72, 72), text)
    d.save(str(path))
    d.close()
    return path


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.fixture()
def F(client, H):
    return setup_factory(client, H, n_components=3, qty=10, sheets=5)


@pytest.fixture()
def vault(client, H, tmp_path):
    root = tmp_path / "Drawings"
    make_pdf(root / "CustomerA" / "DWG-001_RevB.pdf", "DWG-001 Bracket SS304 3 mm Rev B")
    make_pdf(root / "CustomerA" / "DWG-002.pdf", "DWG-002 Plate 2 mm")
    make_pdf(root / "CustomerB" / "scan.pdf", "")                      # no text: needs manual confirmation
    (root / "CustomerA" / "notes.txt").write_text("not a drawing")
    r = client.post("/drawings/folders", headers=H["admin"], json={"path": str(root)})
    assert r.status_code == 201, r.text
    rep = client.post("/drawings/scan", headers=H["admin"]).json()[0]
    return {"root": root, "fid": r.json()["id"], "rep": rep}


def files(client, H, **kw):
    return {f["filename"]: f for f in client.get("/drawings", headers=H["admin"], params=kw).json()}


def test_only_managers_configure_vault(client, H, tmp_path):
    assert client.post("/drawings/folders", headers=H["employee"], json={"path": str(tmp_path)}).status_code == 403
    assert client.get("/drawings", headers=H["employee"]).status_code == 403
    assert client.post("/drawings/folders", headers=H["admin"], json={"path": str(tmp_path / "nope")}).status_code == 422


def test_scan_indexes_pdfs_extracts_text_and_requires_confirmation(client, H, vault):
    assert vault["rep"]["new"] == 3 and vault["rep"]["error"] == ""
    f = files(client, H)
    assert set(f) == {"DWG-001_RevB.pdf", "DWG-002.pdf", "scan.pdf"}           # txt ignored
    a = f["DWG-001_RevB.pdf"]
    assert a["drawing_number"] == "DWG-001" and a["revision"] == "B" and a["has_text"]
    assert a["meta"]["material_hint"] == "SS304" and a["meta"]["thickness_hint_mm"] == "3"
    assert a["meta_confidence"] >= 0.9 and a["needs_confirmation"]
    s = f["scan.pdf"]
    assert not s["has_text"] and s["meta_confidence"] <= 0.5 and any("OCR" in n for n in s["meta"]["notes"])


def test_originals_untouched_and_unchanged_files_not_reread(client, H, vault):
    p = vault["root"] / "CustomerA" / "DWG-002.pdf"
    before = sha(p)
    rep = client.post("/drawings/scan", headers=H["admin"]).json()[0]
    assert rep["unchanged"] == 3 and rep["new"] == 0 and sha(p) == before


def test_search_filters(client, H, vault):
    assert list(files(client, H, q="DWG-002")) == ["DWG-002.pdf"]
    assert list(files(client, H, material="ss304")) == ["DWG-001_RevB.pdf"]
    assert list(files(client, H, unconfirmed=True)) and len(files(client, H, unconfirmed=True)) == 3
    did = files(client, H)["DWG-002.pdf"]["id"]
    r = client.patch(f"/drawings/{did}/metadata", headers=H["admin"], json={"revision": "c"})
    assert r.json()["revision"] == "C" and r.json()["meta_confirmed"]


def test_moved_file_keeps_identity_and_links(client, H, vault, F):
    f = files(client, H)["DWG-001_RevB.pdf"]
    client.post("/drawings/links", headers=H["admin"], json={"component_id": F["comps"][0]["id"], "drawing_file_id": f["id"]})
    src = vault["root"] / "CustomerA" / "DWG-001_RevB.pdf"
    dst = vault["root"] / "Archive" / "DWG-001_RevB.pdf"
    dst.parent.mkdir()
    shutil.move(src, dst)
    rep = client.post("/drawings/scan", headers=H["admin"]).json()[0]
    # missing first (old path gone) is resolved by the same scan: the identical content reappears elsewhere
    assert rep["moved"] == 1 and rep["new"] == 0 and rep["missing"] == 0
    after = files(client, H)["DWG-001_RevB.pdf"]
    assert after["status"] == "active"
    st = client.get(f"/drawings/components/{F['comps'][0]['id']}", headers=H["admin"]).json()
    assert st["state"] == "ok"


def test_missing_file_is_reported_as_missing_on_server(client, H, vault, F, db):
    f = files(client, H)["DWG-001_RevB.pdf"]
    cid = F["comps"][0]["id"]
    client.post("/drawings/links", headers=H["admin"], json={"component_id": cid, "drawing_file_id": f["id"]})
    (vault["root"] / "CustomerA" / "DWG-001_RevB.pdf").unlink()
    rep = client.post("/drawings/scan", headers=H["admin"]).json()[0]
    assert rep["missing"] == 1
    st = client.get(f"/drawings/components/{cid}", headers=H["admin"]).json()
    assert st["state"] == "missing_on_server" and "missing" in st["message"] and "server" in st["message"]
    r = client.get(f"/drawings/components/{cid}/file", headers=H["admin"])
    assert r.status_code == 404 and r.headers["X-Drawing-State"] == "missing_on_server"
    assert "missing" in r.json()["detail"]
    assert client.get(f"/drawings/{f['id']}/file", headers=H["admin"]).status_code == 404
    # file comes back -> serves again
    make_pdf(vault["root"] / "CustomerA" / "DWG-001_RevB.pdf", "DWG-001 Bracket SS304 3 mm Rev B")
    assert client.post("/drawings/scan", headers=H["admin"]).json()[0]["error"] == ""


def test_no_drawing_linked_message(client, H, vault, F):
    cid = F["comps"][2]["id"]
    st = client.get(f"/drawings/components/{cid}", headers=H["admin"]).json()
    assert st["state"] == "no_drawing_linked" and "No drawing is linked" in st["message"]
    r = client.get(f"/drawings/components/{cid}/file", headers=H["admin"])
    assert r.status_code == 404 and r.headers["X-Drawing-State"] == "no_drawing_linked"


def test_unreachable_folder_marks_nothing_missing(client, H, vault, tmp_path):
    hidden = tmp_path / "Hidden"
    vault["root"].rename(hidden)
    rep = client.post("/drawings/scan", headers=H["admin"]).json()[0]
    assert rep["error"] and rep["missing"] == 0
    assert len(files(client, H)) == 3                                   # all still 'active'
    hidden.rename(vault["root"])
    assert client.post("/drawings/scan", headers=H["admin"]).json()[0]["unchanged"] == 3


def test_modified_file_creates_new_version_and_needs_approval(client, H, vault, F):
    f = files(client, H)["DWG-002.pdf"]
    cid = F["comps"][1]["id"]
    client.post("/drawings/links", headers=H["admin"], json={"component_id": cid, "drawing_file_id": f["id"]})
    make_pdf(vault["root"] / "CustomerA" / "DWG-002.pdf", "DWG-002 Plate 2 mm Rev D changed")
    rep = client.post("/drawings/scan", headers=H["admin"]).json()[0]
    assert rep["modified"] == 1
    old = client.get("/drawings", headers=H["admin"], params={"status": "replaced"}).json()
    assert len(old) == 1 and old[0]["id"] == f["id"] and old[0]["replaced_by_id"]
    st = client.get(f"/drawings/components/{cid}", headers=H["admin"]).json()
    assert st["state"] == "changed_pending_approval"                    # never silently swapped
    new_id = old[0]["replaced_by_id"]
    # superseding needs replace + reason
    body = {"component_id": cid, "drawing_file_id": new_id}
    assert client.post("/drawings/links", headers=H["admin"], json=body).status_code == 409
    assert client.post("/drawings/links", headers=H["admin"], json={**body, "replace": True, "reason": "Customer rev D"}).status_code == 201
    st = client.get(f"/drawings/components/{cid}", headers=H["admin"]).json()
    assert st["state"] == "ok" and st["revision"] == "D" and len(st["history"]) == 2
    assert [h["is_active"] for h in st["history"]] == [False, True]    # history kept


def test_replacing_a_linked_file_requires_replaced_version_not_old_row(client, H, vault, F):
    f = files(client, H)["DWG-002.pdf"]
    make_pdf(vault["root"] / "CustomerA" / "DWG-002.pdf", "DWG-002 changed")
    client.post("/drawings/scan", headers=H["admin"])
    r = client.post("/drawings/links", headers=H["admin"], json={"component_id": F["comps"][1]["id"], "drawing_file_id": f["id"]})
    assert r.status_code == 422


def test_suggestions_unique_ambiguous_none_and_bulk_link(client, H, vault, F):
    make_pdf(vault["root"] / "CustomerB" / "DWG-002.pdf", "DWG-002 different plate")    # 2nd, different file for DWG-002
    client.post("/drawings/scan", headers=H["admin"])
    oid = F["order"]["id"]
    r = {i["name"]: i for i in client.get(f"/drawings/orders/{oid}/suggestions", headers=H["admin"]).json()}
    assert r["Bracket 1"]["status"] == "unique_match"
    assert r["Bracket 2"]["status"] == "choose" and len(r["Bracket 2"]["candidates"]) == 2
    assert r["Bracket 3"]["status"] == "no_drawing_found"
    res = client.post(f"/drawings/orders/{oid}/link-unique", headers=H["admin"]).json()
    assert res["linked"] == [F["comps"][0]["id"]]                       # only the certain one
    assert {s["status"] for s in res["needs_admin_choice"]} == {"choose", "no_drawing_found"}


def test_identical_copies_are_not_ambiguous(client, H, vault, F):
    shutil.copy(vault["root"] / "CustomerA" / "DWG-002.pdf", vault["root"] / "CustomerB" / "DWG-002.pdf")
    rep = client.post("/drawings/scan", headers=H["admin"]).json()[0]
    assert rep["duplicates"] == 1
    s = client.get(f"/drawings/components/{F['comps'][1]['id']}/suggestions", headers=H["admin"]).json()
    assert len(s) == 2 and all(x["unique_exact"] for x in s)


def test_worker_sees_drawing_for_assigned_and_claimable_parts(client, H, vault, F):
    f = files(client, H)["DWG-001_RevB.pdf"]
    cid = F["comps"][0]["id"]
    client.post("/drawings/links", headers=H["admin"], json={"component_id": cid, "drawing_file_id": f["id"]})
    uid, hdr = mk_worker(client, H, "alice")
    # part is open & claimable -> worker may check it
    r = client.get(f"/drawings/components/{cid}/file", headers=hdr)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    s = steps_of(client, H, cid)["Designing"]
    assert client.post(f"/tasks/{s['id']}/assign", headers=H["admin"], json={"assignee_id": uid, "machine_id": None}).status_code == 200
    mine = client.get("/drawings/my-tasks", headers=hdr).json()
    assert [(m["component_id"], m["drawing_state"]) for m in mine] == [(cid, "ok")]
    # a worker cannot reach vault management or arbitrary drawings
    assert client.get(f"/drawings/{f['id']}/file", headers=hdr).status_code == 403
    assert client.get("/drawings", headers=hdr).status_code == 403
    # worker response never exposes server paths
    body = client.get(f"/drawings/components/{cid}", headers=hdr).json()
    assert "rel_path" not in str(body) and str(vault["root"]) not in str(body)


def test_access_rule_denies_unrelated_user_and_path_escape_is_blocked(client, H, vault, F, db):
    from app.models import User
    comp = db.get(Component, F["comps"][0]["id"])
    emp = db.scalar(select(User).where(User.username == "employee"))
    assert svc.can_view_component_drawing(db, emp, comp, set()) is False          # no claim right, nothing assigned
    row = db.scalar(select(DrawingFile).where(DrawingFile.filename == "DWG-002.pdf"))
    (vault["root"].parent / "secret.pdf").write_bytes(b"%PDF-1.4 secret")
    row.rel_path = "../secret.pdf"
    assert svc.resolve_path(db, row) is None
    db.rollback()


def test_links_and_scans_are_audited(client, H, vault, F):
    f = files(client, H)["DWG-001_RevB.pdf"]
    client.post("/drawings/links", headers=H["admin"], json={"component_id": F["comps"][0]["id"], "drawing_file_id": f["id"]})
    acts = {l["action"] for l in client.get("/audit", headers=H["owner"]).json()}
    assert {"drawings.folder_add", "drawings.scan", "drawings.link"} <= acts


def test_migration_0011_down_and_up_keeps_older_data(client, H, F):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text
    from app.core.db import engine
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0010")
    with engine.begin() as c:
        assert c.execute(text("select count(*) from components")).scalar() == 3          # production data untouched
        assert c.execute(text("select to_regclass('drawing_files')")).scalar() is None
    command.upgrade(cfg, "head")
    with engine.begin() as c:
        assert c.execute(text("select to_regclass('component_drawings')")).scalar() is not None


def test_vault_viewer_pages_search_and_messages(client, H, vault, F):
    f = files(client, H)["DWG-001_RevB.pdf"]
    cid = F["comps"][0]["id"]
    # not linked yet -> says so
    r = client.get(f"/drawings/components/{cid}/info", headers=H["admin"])
    assert r.status_code == 404 and "No drawing is linked" in r.json()["detail"] and r.headers["X-Drawing-State"] == "no_drawing_linked"
    client.post("/drawings/links", headers=H["admin"], json={"component_id": cid, "drawing_file_id": f["id"]})
    uid, hdr = mk_worker(client, H, "viewer1")                                     # claimable part -> worker may check it
    info = client.get(f"/drawings/components/{cid}/info", headers=hdr).json()
    assert info["pages"] == 1 and info["drawing_number"] == "DWG-001" and info["revision"] == "B" and info["state"] == "ok"
    png = client.get(f"/drawings/components/{cid}/page/1.png?scale=1.0&rotate=90", headers=hdr)
    assert png.status_code == 200 and png.content[:8] == b"\x89PNG\r\n\x1a\n"
    thumb = client.get(f"/drawings/components/{cid}/page/1.png?thumb=true", headers=hdr).content
    assert 0 < len(thumb) < len(client.get(f"/drawings/components/{cid}/page/1.png?scale=2.0", headers=hdr).content)
    assert client.get(f"/drawings/components/{cid}/page/1.png?rotate=45", headers=hdr).status_code == 422
    assert client.get(f"/drawings/components/{cid}/page/9.png", headers=hdr).status_code == 404
    s = client.get(f"/drawings/components/{cid}/search?q=Bracket", headers=hdr).json()
    assert s["pages"] == [{"page": 1, "matches": 1}] and s["has_text_layer"]
    assert client.get(f"/drawings/components/{cid}/search?q=zzzz", headers=hdr).json()["pages"] == []
    # file disappears -> viewer endpoints say it is missing on the server
    (vault["root"] / "CustomerA" / "DWG-001_RevB.pdf").unlink()
    client.post("/drawings/scan", headers=H["admin"])
    for path in ("info", "page/1.png", "search?q=x"):
        r = client.get(f"/drawings/components/{cid}/{path}", headers=hdr)
        assert r.status_code == 404 and "missing" in r.json()["detail"] and "server" in r.json()["detail"], path
        assert r.headers["X-Drawing-State"] == "missing_on_server"


def test_vault_viewer_blocks_workers_without_a_reason_to_see_the_part(client, H, vault, F, db):
    from app.models import User
    cid = F["comps"][0]["id"]
    f = files(client, H)["DWG-001_RevB.pdf"]
    client.post("/drawings/links", headers=H["admin"], json={"component_id": cid, "drawing_file_id": f["id"]})
    # employee in the default fixture has tasks.claim, so remove it to prove the rule (no assignment, no claim right)
    emp = db.scalar(select(User).where(User.username == "employee"))
    assert svc.can_view_component_drawing(db, emp, db.get(Component, cid), set()) is False
