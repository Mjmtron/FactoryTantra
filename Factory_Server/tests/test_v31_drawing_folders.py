"""v3.1 Drawing Vault: server folder registration, validation, order association, availability and safe matching."""
import os
import time
import pytest
from app.core.config import get_settings
from app.services import drawings as svc
from tests.test_drawings import make_pdf
from tests.test_integration import setup_factory


@pytest.fixture()
def F(client, H):
    return setup_factory(client, H, n_components=3, qty=10, sheets=5)


def reg(client, H, path, **kw):
    return client.post("/drawings/folders", headers=H["admin"], json={"path": str(path), **kw})


def test_register_for_order_label_and_normalisation(client, H, F, tmp_path):
    root = tmp_path / "Orders" / "ABC" / "FT-1025" / "Drawings"
    make_pdf(root / "DWG-001.pdf", "DWG-001")
    r = reg(client, H, str(root) + os.sep, label="ABC drawings", order_id=F["order"]["id"])
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["path"] == str(root) and j["order_number"] == "1001" and j["label"] == "ABC drawings" and j["access"]["pdf_count"] == 1
    assert [f["id"] for f in client.get(f"/drawings/folders?order_id={F['order']['id']}", headers=H["admin"]).json()] == [j["id"]]
    assert reg(client, H, root, order_id=999999).status_code in (409, 422)


def test_duplicates_overlaps_and_bad_paths_are_refused(client, H, F, tmp_path):
    root = tmp_path / "Drw"
    make_pdf(root / "sub" / "A.pdf", "A")
    assert reg(client, H, root).status_code == 201
    assert reg(client, H, str(root) + "/").status_code == 409                       # same folder, other spelling
    assert reg(client, H, str(root).upper()).status_code in (409, 422)               # case variant is the same folder (or does not exist)
    assert reg(client, H, root / "sub").status_code == 409                          # inside a registered folder: would index twice
    assert reg(client, H, tmp_path).status_code == 409                              # contains a registered folder
    assert reg(client, H, str(root / "sub" / ".." / "..")).status_code == 422       # directory traversal
    assert reg(client, H, "relative/path").status_code == 422
    assert reg(client, H, "D:\\Factory\\Orders\\ABC\\Drawings\\").status_code == 422   # Windows path on a Linux server: clear refusal
    assert reg(client, H, root / "sub" / "A.pdf").status_code == 422                # a file, not a folder
    assert reg(client, H, tmp_path / "missing").status_code == 422


def test_only_approved_directories_when_configured(client, H, tmp_path, monkeypatch):
    ok, bad = tmp_path / "approved" / "x", tmp_path / "other"
    make_pdf(ok / "a.pdf", "a")
    make_pdf(bad / "b.pdf", "b")
    monkeypatch.setattr(get_settings(), "drawing_allowed_roots", str(tmp_path / "approved"))
    assert client.get("/drawings/folders/policy", headers=H["admin"]).json()["restricted"] is True
    r = reg(client, H, bad)
    assert r.status_code == 422 and "approved" in r.json()["detail"]
    assert reg(client, H, ok).status_code == 201
    link = tmp_path / "approved" / "escape"                                           # symlink out of the approved area
    os.symlink(bad, link)
    assert reg(client, H, link).status_code == 422


def test_verify_reports_state_and_renamed_folder_can_be_repointed(client, H, F, tmp_path):
    root = tmp_path / "Drw"
    make_pdf(root / "DWG-001.pdf", "DWG-001")
    fid = reg(client, H, root, order_id=F["order"]["id"]).json()["id"]
    client.post("/drawings/scan", headers=H["admin"])
    cid = F["comps"][0]["id"]
    fl = client.get("/drawings", headers=H["admin"]).json()[0]["id"]
    assert client.post("/drawings/links", headers=H["admin"], json={"component_id": cid, "drawing_file_id": fl}).status_code == 201
    v = client.post(f"/drawings/folders/{fid}/verify", headers=H["admin"]).json()
    assert v["verify_state"] == "ok" and v["last_verified_at"]
    moved = tmp_path / "Renamed"
    root.rename(moved)
    v = client.post(f"/drawings/folders/{fid}/verify", headers=H["admin"]).json()
    assert v["verify_state"] == "missing" and "not found" in v["access"]["message"].lower()
    assert client.get(f"/drawings/orders/{F['order']['id']}/availability", headers=H["admin"]).json()["warnings"]
    r = client.patch(f"/drawings/folders/{fid}", headers=H["admin"], json={"path": str(moved)})
    assert r.status_code == 200 and r.json()["rescan"]["unchanged"] + r.json()["rescan"]["new"] + r.json()["rescan"]["moved"] >= 1
    st = client.get(f"/drawings/components/{cid}", headers=H["admin"]).json()
    assert st["state"] == "ok"                                                        # link survived the folder rename
    assert client.patch(f"/drawings/folders/{fid}", headers=H["admin"], json={"path": "../x"}).status_code == 422
    assert client.patch(f"/drawings/folders/{fid}", headers=H["admin"], json={"order_id": None}).json()["order_id"] is None


def test_dead_share_times_out_instead_of_hanging(monkeypatch):
    monkeypatch.setattr(get_settings(), "drawing_check_timeout_s", 1)
    real = os.path.exists
    monkeypatch.setattr(os.path, "exists", lambda p: (time.sleep(3), real(p))[1])
    t0 = time.time()
    r = svc.accessibility("/some/unc/share")
    assert r["state"] == "unavailable" and time.time() - t0 < 2.5


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read everything")
def test_unreadable_folder_is_reported(tmp_path):
    d = tmp_path / "locked"
    d.mkdir()
    d.chmod(0)
    try:
        assert svc.accessibility(str(d))["state"] == "unreadable"
    finally:
        d.chmod(0o700)


def test_matching_never_silently_chooses(client, H, F, tmp_path):
    root = tmp_path / "Drw"
    make_pdf(root / "ABC" / "DWG-001.pdf", "DWG-001 version one")                     # unique for part 1
    make_pdf(root / "ABC" / "DWG-002.pdf", "DWG-002 first")
    make_pdf(root / "OLD" / "DWG-002.pdf", "DWG-002 second, different content")       # ambiguous for part 2
    # part 3 (DWG-003): no drawing at all
    reg(client, H, root, order_id=F["order"]["id"])
    client.post("/drawings/scan", headers=H["admin"])
    a = client.get(f"/drawings/orders/{F['order']['id']}/availability", headers=H["admin"]).json()
    st = {p["part"]: p for p in a["parts"]}
    # V4.2: an exact, unique match inside the ORDER'S OWN folder is linked automatically; the ambiguous one is never chosen silently
    assert st["DWG-001"]["state"] == "ok" and st["DWG-002"]["state"] == "choose" and st["DWG-003"]["state"] == "no_drawing_found"
    assert len(st["DWG-002"]["candidates"]) == 2 and a["problems"] == 2 and a["ok"] == 1
    assert any("DWG-003" in w for w in a["warnings"])
    r = client.post(f"/drawings/orders/{F['order']['id']}/link-unique", headers=H["admin"]).json()
    assert len(r["linked"]) == 0 and len(r["needs_admin_choice"]) == 2                 # nothing left that is certain
    a = client.get(f"/drawings/orders/{F['order']['id']}/availability", headers=H["admin"]).json()
    assert a["ok"] == 1 and {p["part"]: p["state"] for p in a["parts"]}["DWG-002"] == "choose"


def test_order_folder_breaks_ties_between_identical_names(client, H, F, tmp_path):
    root = tmp_path / "Drw"
    make_pdf(root / "ThisOrder" / "DWG-001.pdf", "DWG-001 for this order")
    make_pdf(root / "Archive" / "DWG-001.pdf", "DWG-001 archive copy, different")
    fid = reg(client, H, root / "ThisOrder", order_id=F["order"]["id"]).json()["id"]
    reg(client, H, root / "Archive")
    client.post("/drawings/scan", headers=H["admin"])
    a = client.get(f"/drawings/orders/{F['order']['id']}/availability", headers=H["admin"]).json()
    p1 = next(p for p in a["parts"] if p["part"] == "DWG-001")
    assert p1["state"] == "ok"        # V4.2: linked automatically - and to the copy in THIS order's folder, not the archive copy
    files = {f["id"]: f for f in client.get("/drawings", headers=H["admin"]).json()}
    m = client.get(f"/drawings/orders/{F['order']['id']}/manifest", headers=H["admin"]).json()
    row = next(r for r in m["rows"] if r["drawing_number"] == "DWG-001")
    assert row["state"] == "linked" and files[row["linked"]["drawing_file_id"]]["folder_id"] == fid


def test_workers_never_see_server_paths(client, H, F, tmp_path):
    root = tmp_path / "SecretFactoryShare"
    make_pdf(root / "DWG-001.pdf", "DWG-001")
    reg(client, H, root, order_id=F["order"]["id"])
    client.post("/drawings/scan", headers=H["admin"])
    r = client.get(f"/drawings/orders/{F['order']['id']}/availability", headers=H["employee"])
    assert r.status_code == 200 and "SecretFactoryShare" not in r.text and "candidates" not in r.text
    assert client.get("/drawings/folders", headers=H["employee"]).status_code == 403
    assert client.post("/drawings/folders/1/verify", headers=H["employee"]).status_code == 403
    assert client.get("/drawings/orders/999999/availability", headers=H["employee"]).status_code == 404
