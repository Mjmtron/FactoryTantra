"""V4.0 Drawing Vault: server-side folder browser, aliases, hierarchy matching, scan status."""
import os
import shutil
import pytest
from sqlalchemy import select
from app.core.config import get_settings
from app.models import AuditLog, ComponentDrawing
from tests.test_drawings import make_pdf
from tests.test_integration import setup_factory


@pytest.fixture()
def F(client, H):
    return setup_factory(client, H, n_components=3, qty=10, sheets=5)


@pytest.fixture()
def lib(tmp_path, monkeypatch):
    """Ref PDF/<company>/<product>/<variant>/drawing.pdf, with Ref PDF approved as the only browsable root."""
    root = tmp_path / "Ref PDF"
    make_pdf(root / "Company X" / "Product X" / "Variant 1" / "DWG-001.pdf", "DWG-001 company X")
    make_pdf(root / "Company B" / "Product Z" / "DWG-001.pdf", "DWG-001 company B")      # same number, other company
    make_pdf(root / "Company B" / "Product Z" / "DWG-002.pdf", "DWG-002 company B")      # only exists in another company's folder
    monkeypatch.setattr(get_settings(), "drawing_allowed_roots", str(root))
    return root


def register_and_scan(client, H, root):
    r = client.post("/drawings/folders", headers=H["admin"], json={"path": str(root), "label": "Library"})
    assert r.status_code == 201, r.text
    s = client.post("/drawings/scan", headers=H["admin"])
    assert s.status_code == 200
    return r.json()["id"], s.json()


# ---- browser -------------------------------------------------------------------------------------------------
def test_browser_disabled_without_approved_roots(client, H, tmp_path):
    r = client.get("/drawings/browse", headers=H["admin"])
    assert r.status_code == 409 and "DRAWING_ALLOWED_ROOTS" in r.json()["detail"]


def test_browser_navigates_only_inside_approved_roots(client, H, lib, tmp_path):
    top = client.get("/drawings/browse", headers=H["admin"]).json()
    assert top["is_root_list"] and top["entries"][0]["path"] == str(lib)
    lvl1 = client.get("/drawings/browse", params={"path": str(lib)}, headers=H["admin"]).json()
    assert {e["name"] for e in lvl1["entries"]} == {"Company B", "Company X"} and lvl1["parent"] is None and lvl1["at_root"]
    cx = next(e for e in lvl1["entries"] if e["name"] == "Company X")
    assert cx["has_subfolders"] is True and cx["registered"] is False
    lvl2 = client.get("/drawings/browse", params={"path": cx["path"]}, headers=H["admin"]).json()
    assert lvl2["parent"] == str(lib) and [e["name"] for e in lvl2["entries"]] == ["Product X"]
    cb = client.get("/drawings/browse", params={"path": str(lib / "Company B" / "Product Z")}, headers=H["admin"]).json()
    assert cb["entries"] == []                                   # PDF files are never listed, only folders
    assert client.get("/drawings/browse", params={"path": str(tmp_path)}, headers=H["admin"]).status_code == 403    # outside approved area
    assert client.get("/drawings/browse", params={"path": str(lib / ".." )}, headers=H["admin"]).status_code == 422  # traversal
    assert client.get("/drawings/browse", params={"path": str(lib / "nope")}, headers=H["admin"]).status_code == 404


def test_browser_hides_symlinks_that_escape_and_marks_registered(client, H, lib, tmp_path):
    outside = tmp_path / "secret"
    outside.mkdir()
    os.symlink(outside, lib / "escape")
    names = {e["name"] for e in client.get("/drawings/browse", params={"path": str(lib)}, headers=H["admin"]).json()["entries"]}
    assert "escape" not in names
    assert client.get("/drawings/browse", params={"path": str(lib / "escape")}, headers=H["admin"]).status_code == 403
    client.post("/drawings/folders", headers=H["admin"], json={"path": str(lib)})
    assert client.get("/drawings/browse", params={"path": str(lib)}, headers=H["admin"]).json()["registered"] is True


def test_browser_needs_drawings_manage(client, H, lib):
    assert client.get("/drawings/browse", headers=H["employee"]).status_code == 403


# ---- aliases -------------------------------------------------------------------------------------------------
def test_alias_crud_validation_and_audit(client, H, db):
    A = lambda **k: client.post("/drawings/aliases", headers=H["admin"], json=k)
    a = A(kind="company", alias="ABC Ind.", canonical="ABC Industries")
    assert a.status_code == 201
    assert A(kind="company", alias="abc ind", canonical="Other").status_code == 409                 # duplicate once punctuation/case ignored
    assert A(kind="company", alias="X", canonical="ABC Industries").status_code in (201,)            # many aliases per canonical is fine
    assert A(kind="company", alias="ABC Industries", canonical="ABC-Industries").status_code == 422  # same name
    assert A(kind="company", alias="Foo", canonical="ABC Ind.").status_code == 409                   # canonical is itself an alias (no chains)
    assert A(kind="product", alias="ABC Ind.", canonical="Widget").status_code == 201                # kinds are independent
    assert A(kind="bogus", alias="a", canonical="b").status_code == 422
    aid = a.json()["id"]
    p = client.patch(f"/drawings/aliases/{aid}", headers=H["admin"], json={"alias": "ABC Industries Pvt Ltd"})
    assert p.status_code == 200 and p.json()["alias"] == "ABC Industries Pvt Ltd"
    assert len(client.get("/drawings/aliases?kind=company", headers=H["admin"]).json()) == 2
    assert client.delete(f"/drawings/aliases/{aid}", headers=H["admin"]).status_code == 204
    assert client.delete(f"/drawings/aliases/{aid}", headers=H["admin"]).status_code == 404
    acts = [x.action for x in db.scalars(select(AuditLog))]
    assert {"drawings.alias_add", "drawings.alias_edit", "drawings.alias_delete"} <= set(acts)
    assert client.post("/drawings/aliases", headers=H["employee"], json={"kind": "company", "alias": "q", "canonical": "r"}).status_code == 403


# ---- matching ------------------------------------------------------------------------------------------------
def order_status(client, H, F):
    return {i["name"]: i for i in client.get(f"/drawings/orders/{F['order']['id']}/suggestions", headers=H["admin"]).json()}


def test_company_folder_narrows_duplicate_numbers_to_one_unique_match(client, H, F, lib):
    register_and_scan(client, H, lib)
    st = order_status(client, H, F)
    b1 = st["Bracket 1"]                                          # DWG-001 exists under Company X and Company B
    assert b1["status"] == "unique_match", b1
    top = b1["candidates"][0]
    assert top["company"] == "Company X" and top["product"] == "Product X" and top["variant"] == "Variant 1" and top["company_match"]
    assert top["folder"] == "Company X/Product X/Variant 1" and top["unique_exact"]
    other = next(c for c in b1["candidates"] if c["company"] == "Company B")
    assert other["unique_exact"] is False


def test_drawing_in_another_known_company_folder_is_never_unique(client, H, F, lib):
    client.post("/companies", headers=H["owner"], json={"name": "Company B"})
    register_and_scan(client, H, lib)
    st = order_status(client, H, F)
    b2 = st["Bracket 2"]                                          # DWG-002 only exists in Company B's folder
    assert b2["status"] == "choose" and b2["candidates"][0]["company_mismatch"] is True
    assert st["Bracket 3"]["status"] == "no_drawing_found"
    r = client.post(f"/drawings/orders/{F['order']['id']}/link-unique", headers=H["admin"]).json()
    assert r["linked"] == [F["comps"][0]["id"]]                   # only the certain one; nothing uncertain is auto-linked
    assert {s["status"] for s in r["needs_admin_choice"]} == {"choose", "no_drawing_found"}


def test_alias_maps_folder_spelling_to_company(client, H, F, tmp_path, monkeypatch):
    root = tmp_path / "Ref PDF"
    make_pdf(root / "CX Industries Pvt Ltd" / "DWG-001.pdf", "from CX")
    make_pdf(root / "Company B" / "DWG-001.pdf", "from B")
    monkeypatch.setattr(get_settings(), "drawing_allowed_roots", str(root))
    client.post("/companies", headers=H["owner"], json={"name": "Company B"})
    register_and_scan(client, H, root)
    before = order_status(client, H, F)["Bracket 1"]
    assert before["status"] == "choose"                           # 'CX Industries Pvt Ltd' is unknown: two exact matches, ambiguous
    assert client.post("/drawings/aliases", headers=H["admin"], json={"kind": "company", "alias": "CX Industries Pvt Ltd", "canonical": "Company X"}).status_code == 201
    after = order_status(client, H, F)["Bracket 1"]
    assert after["status"] == "unique_match" and after["candidates"][0]["company"] == "CX Industries Pvt Ltd"
    assert client.delete(f"/drawings/aliases/{client.get('/drawings/aliases', headers=H['admin']).json()[0]['id']}", headers=H["admin"]).status_code == 204
    assert order_status(client, H, F)["Bracket 1"]["status"] == "choose"       # removing the alias changes future matching only


def test_product_and_variant_aliases_narrow_further(client, H, F, tmp_path, monkeypatch):
    root = tmp_path / "Ref PDF"
    make_pdf(root / "Company X" / "PX Rev B" / "DWG-900.pdf", "px")
    make_pdf(root / "Company X" / "Product Y" / "DWG-900.pdf", "py")
    monkeypatch.setattr(get_settings(), "drawing_allowed_roots", str(root))
    r = client.post(f"/suborders/{F['sub']['id']}/components", headers=H["owner"], json={
        "name": "Cover plate", "drawing_number": "DWG-900", "required_qty": 2})
    assert r.status_code == 201, r.text
    assert client.patch(f"/suborders/{F['sub']['id']}", headers=H["owner"], json={"description": "Housings for Product X"}).status_code == 200
    register_and_scan(client, H, root)
    cand = lambda: next(i for i in order_status(client, H, F).values() if i["name"] == "Cover plate")
    assert cand()["status"] == "choose"                           # 'PX Rev B' means nothing yet
    client.post("/drawings/aliases", headers=H["admin"], json={"kind": "product", "alias": "PX Rev B", "canonical": "Product X"})
    c = cand()
    assert c["status"] == "unique_match" and c["candidates"][0]["product"] == "PX Rev B" and c["candidates"][0]["product_match"]


def test_hierarchy_only_applies_to_library_folders_not_order_folders(client, H, F, tmp_path):
    f = tmp_path / "Order folder"
    make_pdf(f / "sub" / "Deeper" / "DWG-001.pdf", "o")
    client.post("/drawings/folders", headers=H["admin"], json={"path": str(f), "order_id": F["order"]["id"]})
    client.post("/drawings/scan", headers=H["admin"])
    cid = order_status(client, H, F)["Bracket 1"]["component_id"]       # V4.2: it was linked automatically; suggestions still describe it
    c = client.get(f"/drawings/components/{cid}/suggestions", headers=H["admin"]).json()[0]
    assert c["company"] == "" and c["product"] == "" and c["folder"] == "sub/Deeper"


# ---- status / names / unmatched -----------------------------------------------------------------------------
def test_scan_status_counts_new_modified_moved_missing_duplicates(client, H, F, lib):
    fid, rep = register_and_scan(client, H, lib)
    s = client.get("/drawings/library/status", headers=H["admin"]).json()
    assert s["total_indexed"] == 3 and s["last_scan"]["new"] == 3 and s["last_scan"]["trigger"] == "manual" and s["last_scan_at"]
    assert s["unmatched_drawings"] == 3 and s["approved_roots_configured"] is True
    shutil.copy(lib / "Company B" / "Product Z" / "DWG-002.pdf", lib / "Company B" / "copy.pdf")           # identical content
    shutil.move(str(lib / "Company X" / "Product X" / "Variant 1" / "DWG-001.pdf"), str(lib / "Company X" / "Product X" / "DWG-001.pdf"))
    os.remove(lib / "Company B" / "Product Z" / "DWG-001.pdf")
    make_pdf(lib / "Company B" / "Product Z" / "DWG-002.pdf", "DWG-002 REVISED")
    client.post("/drawings/scan", headers=H["admin"])
    s = client.get("/drawings/library/status", headers=H["admin"]).json()["last_scan"]
    assert s["duplicates"] >= 1 and s["moved"] == 1 and s["missing"] == 1 and s["modified"] == 1


def test_changed_file_never_silently_replaces_an_approved_link(client, H, F, lib):
    register_and_scan(client, H, lib)
    client.post(f"/drawings/orders/{F['order']['id']}/link-unique", headers=H["admin"])
    make_pdf(lib / "Company X" / "Product X" / "Variant 1" / "DWG-001.pdf", "DWG-001 company X REVISED")
    client.post("/drawings/scan", headers=H["admin"])
    link = client.get(f"/drawings/components/{F['comps'][0]['id']}", headers=H["admin"]).json()
    blob = str(link)
    assert "changed" in blob.lower() or "review" in blob.lower()


def test_names_worklist_and_unmatched_list(client, H, F, lib):
    client.post("/companies", headers=H["owner"], json={"name": "Company X"}) if False else None
    register_and_scan(client, H, lib)
    names = {n["name"]: n for n in client.get("/drawings/library/names?kind=company", headers=H["admin"]).json()}
    assert names["Company X"]["files"] == 1 and names["Company X"]["mapped"] is True      # equals an existing company
    assert names["Company B"]["mapped"] is False                                           # not yet an identity: admin to map it
    prods = {n["name"] for n in client.get("/drawings/library/names?kind=product", headers=H["admin"]).json()}
    assert prods == {"Product X", "Product Z"}
    un = client.get("/drawings/library/unmatched", headers=H["admin"]).json()
    assert len(un) == 3 and {u["company"] for u in un} == {"Company X", "Company B"} and all(u["folder"] for u in un)
    assert client.get("/drawings/library/names?kind=zzz", headers=H["admin"]).status_code == 422


def test_workers_never_see_server_paths(client, H, F, lib):
    register_and_scan(client, H, lib)
    client.post(f"/drawings/orders/{F['order']['id']}/link-unique", headers=H["admin"])
    r = client.get(f"/drawings/orders/{F['order']['id']}/availability", headers=H["employee"])
    assert r.status_code == 200 and str(lib) not in r.text and "Ref PDF" not in r.text
    for p in ("/drawings/library/status", "/drawings/aliases", "/drawings/library/unmatched"):
        assert client.get(p, headers=H["employee"]).status_code == 403
