"""V4.2: the Excel 'pdf name' column is the order's drawing list; the order's own folder (<root>/<company>/<variant>) is the only place
searched; exact names link by themselves, everything uncertain waits for an administrator; extra / missing / odd names never break it."""
from types import SimpleNamespace
import pytest
from app.services import order_drawings as od
from tests.test_excel import approve, preview, xlsx
from tests.test_v41_drawing_chain import make_pdf

HEAD = ["Order Number", "Sub-order Number", "Part Name", "Quantity", "Company", "PDF Name"]


def sheet(order, rows, pn=False):
    return xlsx([[order, f"{order}-A", f"Part {i + 1}", 5, "ABC Industries", pdf] + ([f"PN-{i + 1}"] if pn else [])
                 for i, pdf in enumerate(rows)], headers=HEAD + (["Part Number"] if pn else []))


def import_order(client, H, order, rows, pn=False):
    r = preview(client, H, sheet(order, rows, pn))
    assert r.status_code == 201, r.text
    a = approve(client, H, r.json()["id"])
    assert a.status_code == 200, a.text
    return next(o for o in client.get("/orders", headers=H["admin"]).json() if o["order_number"] == order)


@pytest.fixture()
def lib(client, H, tmp_path, monkeypatch):
    root = tmp_path / "Ref PDF"
    v1 = root / "ABC Industries" / "Variant 1"
    make_pdf(v1 / "BR-101.pdf", "BR-101 variant one")
    make_pdf(v1 / "BR-102 Rev B.pdf", "BR-102")
    make_pdf(v1 / "BR-103.pdf", "BR-103")
    make_pdf(v1 / "EXTRA-1.pdf", "not in the excel sheet")
    make_pdf(root / "ABC Industries" / "Variant 2" / "BR-101.pdf", "BR-101 variant TWO (different)")
    make_pdf(root / "Other Co" / "Variant 1" / "BR-103.pdf", "BR-103 of another company")
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "drawing_allowed_roots", str(root))
    return root


ROWS = ["  br 101.PDF ", "BR-102", "BR-103.pdf", "BR-104.pdf", ""]


def manifest(client, H, oid):
    r = client.get(f"/drawings/orders/{oid}/manifest", headers=H["admin"])
    assert r.status_code == 200, r.text
    return r.json()


def states(m):
    return {r["part"]: r["state"] for r in m["rows"]}


# ---- names: pure ---------------------------------------------------------------------------------------------
def test_clean_names_survive_real_excel_cells():
    c = od.clean_pdf_name
    assert c("  BR-101.PDF ") == "BR-101.PDF" and c(105.0) == "105" and c('"D:\\Drw\\ABC\\BR-7.pdf"') == "BR-7.pdf"
    assert c(None) == "" and c("a   b") == "a b" and c("x\u200b.pdf") == "x.pdf"
    assert od.name_key("BR 101.pdf.pdf") == od.name_key("br-101") == "br101"


def F(i, name, sha=None, **kw):
    return SimpleNamespace(id=i, filename=name, folder_id=1, rel_path=name, revision="", meta=kw.get("meta", {}), sha256=sha or f"sha{i}",
                           duplicate_of_id=None, drawing_number="")


def test_classify_every_kind_of_input():
    files = [F(1, "BR-101.pdf"), F(2, "BR-102 Rev B.pdf"), F(3, "BR-105 R1.pdf"), F(4, "BR-105 R2.pdf"), F(5, "B0X-7.pdf"), F(6, "Long Name Bracket Plate 12.pdf")]
    assert od.classify("br 101", files)[0] == "exact"
    st, c = od.classify("BR-102", files)
    assert st == "probable" and c[0]["drawing_file_id"] == 2                    # other revision: one click, never automatic
    assert od.classify("BR-105", files)[0] == "choose"                          # two revisions of different content
    assert od.classify("BOX-7", files)[0] == "probable"                         # look-alike O/0
    assert od.classify("Long Name Bracket Plate 1", files)[0] == "choose"       # only similar: an administrator decides
    assert od.classify("ZZ-999", files) == ("not_found", []) and od.classify("", files) == ("no_name", [])
    assert od.classify("BR-101", [F(1, "BR-101.pdf", "same"), F(2, "br101.PDF", "same")])[0] == "exact"      # identical copies = one drawing
    assert od.classify("BR-101", [F(1, "BR-101.pdf", "a"), F(2, "br101.PDF", "b")])[0] == "choose"
    st, c = od.classify("BR-101", [F(1, "BR-101.pdf", meta={"read_error": "bad"})])
    assert st == "probable" and "could not be read" in c[0]["reason"]           # a corrupt PDF is never linked silently


# ---- the whole flow ------------------------------------------------------------------------------------------
def test_excel_pdf_column_then_order_folder_links_exact_and_reports_the_rest(client, H, lib):
    o = import_order(client, H, "ORD-9", ROWS)
    comps = {c["name"]: c for c in client.get("/components", headers=H["admin"], params={"order_id": o["id"]}).json()}
    assert comps["Part 1"]["pdf_name"] == "br 101.PDF"                           # read from the "PDF Name" column and tidied
    assert manifest(client, H, o["id"])["summary"]["linked"] == 0 and states(manifest(client, H, o["id"]))["Part 1"] == "no_folder"
    r = client.put(f"/drawings/orders/{o['id']}/folder", headers=H["admin"], json={"path": str(lib / "ABC Industries" / "Variant 1")})
    assert r.status_code == 200, r.text
    m = r.json()["manifest"]
    assert states(m) == {"Part 1": "linked", "Part 2": "probable", "Part 3": "linked", "Part 4": "not_found", "Part 5": "no_name"}
    assert m["summary"]["pdfs_in_folder"] == 4 and [u["filename"] for u in m["unlisted_files"]] == ["EXTRA-1.pdf"]
    assert r.json()["warnings"] == []
    # one click on the probable one (administrator) - or later through the bulk button
    r = client.post(f"/drawings/orders/{o['id']}/match", headers=H["admin"], json={"include_probable": True})
    assert r.status_code == 200 and len(r.json()["linked"]) == 1
    m = manifest(client, H, o["id"])
    assert m["summary"]["linked"] == 3 and m["summary"]["not_found"] == 1
    # a PDF that arrives later is picked up by the normal scan, no click
    make_pdf(lib / "ABC Industries" / "Variant 1" / "BR-104.pdf", "BR-104 arrived later")
    client.post("/drawings/scan", headers=H["admin"])
    assert states(manifest(client, H, o["id"]))["Part 4"] == "linked"
    # workers get no manifest (paths, candidates)
    assert client.get(f"/drawings/orders/{o['id']}/manifest", headers=H["employee"]).status_code == 403


def test_only_the_orders_own_folder_is_searched_even_inside_a_registered_library(client, H, lib):
    reg = client.post("/drawings/folders", headers=H["admin"], json={"path": str(lib), "label": "Library"})
    assert reg.status_code == 201, reg.text
    client.post("/drawings/scan", headers=H["admin"])                           # all variants and companies are indexed
    o = import_order(client, H, "ORD-20", ["BR-101", "BR-103"])
    r = client.put(f"/drawings/orders/{o['id']}/folder", headers=H["admin"], json={"path": str(lib / "ABC Industries" / "Variant 2")})
    assert r.status_code == 200, r.text
    assert r.json()["subpath"].lower() == "abc industries/variant 2"           # attached INSIDE the registered library, nothing indexed twice
    m = r.json()["manifest"]
    assert states(m) == {"Part 1": "linked", "Part 2": "not_found"}             # BR-103 exists elsewhere (Variant 1, Other Co) but not in this folder
    files = {f["id"]: f for f in client.get("/drawings", headers=H["admin"]).json()}
    assert files[m["rows"][0]["linked"]["drawing_file_id"]]["rel_path"].replace("\\", "/") == "ABC Industries/Variant 2/BR-101.pdf"
    # the administrator may still look wider on purpose
    wide = client.get(f"/drawings/components/{m['rows'][1]['component_id']}/suggestions", params={"scope": "all"}, headers=H["admin"]).json()
    assert {c["filename"] for c in wide} == {"BR-103.pdf"} and len(wide) == 2
    assert client.get(f"/drawings/components/{m['rows'][1]['component_id']}/suggestions", headers=H["admin"]).json() == []


def test_folder_chosen_when_placing_the_order_and_wrong_folder_never_blocks_it(client, H, lib):
    cid = client.post("/companies", headers=H["owner"], json={"name": "ABC Industries"}).json()["id"]
    r = client.post("/orders", headers=H["admin"], json={"order_number": "ORD-30", "company_id": cid,
                                                         "drawing_folder": str(lib / "ABC Industries" / "Variant 1")})
    assert r.status_code == 201 and r.json()["drawing_folder"]["attached"] is True, r.text
    o = import_order(client, H, "ORD-30", ["BR-101", "BR-103"])                  # components arrive afterwards (Excel) -> linked on approval
    assert o["id"] == r.json()["id"] and manifest(client, H, o["id"])["summary"]["linked"] == 2
    bad = client.post("/orders", headers=H["admin"], json={"order_number": "ORD-31", "company_id": cid, "drawing_folder": str(lib.parent)})
    assert bad.status_code == 201 and bad.json()["drawing_folder"]["attached"] is False and "approved" in bad.json()["drawing_folder"]["error"]
    wrong = client.post("/orders", headers=H["admin"], json={"order_number": "ORD-32", "company_id": cid,
                                                             "drawing_folder": str(lib / "Other Co" / "Variant 1")})
    assert wrong.status_code == 201 and any("Other Co" in w for w in wrong.json()["drawing_folder"]["warnings"])


def test_two_different_files_with_the_same_name_are_never_picked_silently(client, H, lib):
    make_pdf(lib / "ABC Industries" / "Variant 1" / "old" / "BR-103.pdf", "an older, different BR-103")
    o = import_order(client, H, "ORD-40", ["BR-103", "BR-101"])
    m = client.put(f"/drawings/orders/{o['id']}/folder", headers=H["admin"], json={"path": str(lib / "ABC Industries" / "Variant 1")}).json()["manifest"]
    assert states(m) == {"Part 1": "choose", "Part 2": "linked"} and len(m["rows"][0]["candidates"]) == 2


def test_changing_or_removing_the_folder_never_breaks_existing_links(client, H, lib):
    o = import_order(client, H, "ORD-50", ["BR-101"])
    v1 = {"path": str(lib / "ABC Industries" / "Variant 1")}
    fid = client.put(f"/drawings/orders/{o['id']}/folder", headers=H["admin"], json=v1).json()["folder_id"]
    assert client.put(f"/drawings/orders/{o['id']}/folder", headers=H["admin"], json=v1).status_code == 200       # same folder twice: harmless
    assert len(manifest(client, H, o["id"])["folders"]) == 1
    m = client.delete(f"/drawings/orders/{o['id']}/folder", params={"folder_id": fid}, headers=H["admin"]).json()
    assert m["has_folder"] is False and m["rows"][0]["state"] == "linked"        # the drawing the part already has stays
    assert client.delete(f"/drawings/orders/{o['id']}/folder", params={"folder_id": fid}, headers=H["admin"]).status_code == 404
    assert client.put(f"/drawings/orders/{o['id']}/folder", headers=H["admin"], json={"path": str(lib / "nope")}).status_code == 422
    assert client.put(f"/drawings/orders/{o['id']}/folder", headers=H["employee"], json=v1).status_code == 403


def test_re_importing_a_changed_pdf_name_never_replaces_an_approved_drawing(client, H, lib):
    o = import_order(client, H, "ORD-60", ["BR-101"], pn=True)
    client.put(f"/drawings/orders/{o['id']}/folder", headers=H["admin"], json={"path": str(lib / "ABC Industries" / "Variant 1")})
    r = preview(client, H, sheet("ORD-60", ["BR-103"], pn=True))
    assert r.status_code == 201, r.text
    a = approve(client, H, r.json()["id"])
    assert a.status_code == 200, a.text
    row = manifest(client, H, o["id"])["rows"][0]
    assert row["pdf_name"] == "BR-103" and row["state"] == "linked" and row["linked"]["filename"] == "BR-101.pdf" and row["differs_from_excel"] is True


def test_template_and_export_have_the_pdf_name_column(client, H):
    from openpyxl import load_workbook
    import io
    t = client.get("/excel/template", headers=H["admin"])
    assert t.status_code == 200
    ws = load_workbook(io.BytesIO(t.content)).active
    assert [c.value for c in ws[1]][-1] == "PDF Name"
