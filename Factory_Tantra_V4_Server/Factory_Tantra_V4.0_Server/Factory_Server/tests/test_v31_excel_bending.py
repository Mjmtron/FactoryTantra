"""v3.1 section 4: Excel bending recognition, ambiguity, missing column, preview totals, workflow integration."""
import io
import json
import pytest
from openpyxl import Workbook
from tests.test_v31_parts_bending import mk_company
from tests.test_v31_order_flow import mk_user  # noqa: F401


def sheet(rows, header=("Order Number", "Sub-order Number", "Part No.", "Part Name", "Qty", "Bending")):
    wb = Workbook()
    ws = wb.active
    ws.append(list(header))
    for r in rows:
        ws.append(list(r))
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def prev(client, H, data, **form):
    cid = mk_company(client, H)
    return client.post("/excel/preview", headers=H["admin"], data={"company_id": cid, **form},
                       files={"file": ("o.xlsx", data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})


VALUES = [("Y", True), ("y", True), ("Yes", True), ("YES", True), (1, True), ("True", True), (True, True), (" yes ", True),
          ("N", False), ("No", False), (0, False), ("False", False), (False, False), (None, False), ("", False), ("  ", False)]


def test_every_supported_value_and_empty_cells(client, H):
    rows = [("8001", "8001-A", f"P{i:03d}", f"Part {i}", 5, v) for i, (v, _) in enumerate(VALUES)]
    j = prev(client, H, sheet(rows)).json()
    assert j["summary"]["bending"]["ambiguous"] == 0
    assert client.post(f"/excel/sessions/{j['id']}/approve", headers=H["admin"], json={}).status_code == 200
    o = client.get("/orders", headers=H["admin"]).json()[0]
    parts = {p["part_number"]: p["bending_required"] for p in client.get(f"/orders/{o['id']}", headers=H["admin"]).json()["parts"]}
    for i, (v, exp) in enumerate(VALUES):
        assert parts[f"P{i:03d}"] is exp, (v, exp)


@pytest.mark.parametrize("heading", ["Bending", "Bend", "Bending Required", "Required Bending", "Bend Required", "BENDING REQUIRED", " bend "])
def test_common_headings_are_recognised_case_insensitively(client, H, heading):
    rows = [("8002", "8002-A", "P1", "A", 5, "Y"), ("8002", "8002-A", "P2", "B", 5, None)]
    j = prev(client, H, sheet(rows, header=("Order Number", "Sub-order Number", "Part No.", "Part Name", "Qty", heading))).json()
    b = j["summary"]["bending"]
    assert b["column"] and b["required"] == 1 and b["not_required"] == 1 and not b["no_column"]


def test_preview_totals_and_correction_before_import(client, H):
    rows = [("8003", "8003-A", f"P{i}", f"Part {i}", 5, "Y" if i < 18 else None) for i in range(50)]
    j = prev(client, H, sheet(rows)).json()
    b = j["summary"]["bending"]
    assert b["required"] == 18 and b["not_required"] == 32 and b["total_parts"] == 50
    first = next(c for c in j["changes"] if c["part_number"] == "P0")
    assert first["data"]["bending"]["status"] == "required"


def test_ambiguous_columns_are_shown_not_guessed(client, H):
    hdr = ("Order Number", "Sub-order Number", "Part No.", "Part Name", "Qty", "Bending", "Bend Required")
    rows = [("8004", "8004-A", "P1", "A", 5, "Y", "N"), ("8004", "8004-A", "P2", "B", 5, "N", "Y")]
    j = prev(client, H, sheet(rows, header=hdr)).json()
    b = j["summary"]["bending"]
    assert b["needs_choice"] is True and len(b["candidates"]) == 2


def test_missing_column_forces_an_explicit_choice(client, H):
    hdr = ("Order Number", "Sub-order Number", "Part No.", "Part Name", "Qty")
    rows = [("8005", "8005-A", "P1", "A", 5), ("8005", "8005-A", "P2", "B", 5)]
    j = prev(client, H, sheet(rows, header=hdr)).json()
    b = j["summary"]["bending"]
    assert b["no_column"] and b["needs_default_choice"] and b["default_options"] == ["all", "none", "manual"]
    assert j["summary"]["can_apply"] is False                                             # nothing is assumed silently
    assert client.post(f"/excel/sessions/{j['id']}/approve", headers=H["admin"], json={}).status_code in (409, 422)
    for choice, expect in (("all", True), ("none", False)):
        j = prev(client, H, sheet([(f"80{6 if choice == 'all' else 7}", f"80{6 if choice == 'all' else 7}-A", "P1", "A", 5)], header=hdr),
                 options=json.dumps({"bending_default": choice})).json()
        assert j["summary"]["can_apply"] is True and j["summary"]["bending"]["default"] == choice
        assert client.post(f"/excel/sessions/{j['id']}/approve", headers=H["admin"], json={}).status_code == 200
    j = prev(client, H, sheet([("8008", "8008-A", "P1", "A", 5)], header=hdr), options=json.dumps({"bending_default": "manual"})).json()
    assert j["summary"]["can_apply"] is True
    assert prev(client, H, sheet([("8009", "8009-A", "P1", "A", 5)], header=hdr), options=json.dumps({"bending_default": "x"})).status_code == 422


def test_non_bending_parts_get_no_bending_task_and_flow_continues(client, H):
    rows = [("8010", "8010-A", "P1", "A", 5, "Y"), ("8010", "8010-A", "P2", "B", 5, None)]
    j = prev(client, H, sheet(rows)).json()
    assert client.post(f"/excel/sessions/{j['id']}/approve", headers=H["admin"], json={}).status_code == 200
    o = client.get("/orders", headers=H["admin"]).json()[0]
    ov = client.get(f"/orders/{o['id']}/overview", headers=H["admin"]).json()
    by = {p["part"]: {s["process"]: s for s in p["steps"]} for p in ov["parts"]}
    assert by["P1"]["Bending"]["enabled"] is True
    assert "Bending" not in by["P2"] or by["P2"]["Bending"]["enabled"] is False
    bend = next(s for s in ov["stages"] if s["name"] == "Bending")
    assert bend["total"] == 1                       # only the part that needs bending counts toward the Bending stage
