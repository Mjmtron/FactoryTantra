import io
from datetime import date, timedelta
import pytest
from openpyxl import Workbook, load_workbook
from tests.conftest import login
from tests.test_integration import mk_worker, setup_factory, steps_of
import pytest as _pytest_legacy
pytestmark = _pytest_legacy.mark.usefixtures("legacy_xp")   # these tests verify the per-piece XP modes


@pytest.fixture()
def F(client, H):
    return setup_factory(client, H, n_components=2, qty=10, sheets=30)


def design_some(client, H, F, n=4):
    uid, wh = mk_worker(client, H, "dave")
    st = steps_of(client, H, F["comps"][0]["id"])["Designing"]
    client.post(f"/tasks/{st['id']}/assign", headers=H["admin"], json={"assignee_id": uid})
    r = client.post(f"/tasks/{st['id']}/progress", headers=wh, json={"completed": n})
    assert r.status_code == 200
    return uid, wh, st


# ------------------------------------------------------------------ notifications
def test_messages_read_state_and_permissions(client, H, users):
    r = client.post("/notifications/send", headers=H["owner"], json={"title": "Status?", "role": "employee", "kind": "update_request"})
    assert r.status_code == 200 and r.json()["recipients"] == 1
    n = client.get("/notifications", headers=H["employee"]).json()
    assert n[0]["kind"] == "update_request" and n[0]["is_read"] is False
    assert client.post(f"/notifications/{n[0]['id']}/read", headers=H["employee"]).status_code == 204
    assert client.get("/notifications?unread_only=true", headers=H["employee"]).json() == []
    assert client.post("/notifications/send", headers=H["employee"], json={"title": "x", "role": "admin"}).status_code == 403
    assert client.post(f"/notifications/{n[0]['id']}/read", headers=H["admin"]).status_code == 404  # not theirs
    assert client.post("/notifications/send", headers=H["owner"], json={"title": "x"}).status_code == 422


def test_missed_notifications_sync_after_reconnect(client, H, users):
    client.post("/notifications/send", headers=H["owner"], json={"title": "one", "user_ids": [users["employee"].id]})
    last = client.get("/sync/notifications", headers=H["employee"]).json()[-1]["id"]
    client.post("/notifications/send", headers=H["owner"], json={"title": "two", "user_ids": [users["employee"].id]})
    missed = client.get(f"/sync/notifications?since_id={last}", headers=H["employee"]).json()
    assert [m["title"] for m in missed] == ["two"]


def test_task_assignment_and_completion_notify_right_people(client, H, F):
    uid, wh, st = design_some(client, H, F)
    assert any(n["kind"] == "task_assigned" for n in client.get("/notifications", headers=wh).json())
    client.post(f"/tasks/{st['id']}/progress", headers=wh, json={"completed": 6})
    # v3.1: one part of a 10-part stage finished -> ONE grouped "stage_progress" notice (a full stage sends "task_completed")
    assert any(n["kind"] in ("task_completed", "stage_progress") for n in client.get("/notifications", headers=H["admin"]).json())
    assert not any(n["kind"] in ("task_completed", "stage_progress") for n in client.get("/notifications", headers=wh).json())  # role-based


def test_deadline_scan_notifies_once(client, H, F):
    from app.services.deadlines import deadline_scan
    client.patch(f"/orders/{F['order']['id']}", headers=H["owner"], json={"expected_delivery": str(date.today() + timedelta(days=1))})
    assert deadline_scan()["approaching"] == 1
    assert deadline_scan() == {"approaching": 0, "delayed": 0}
    client.patch(f"/orders/{F['order']['id']}", headers=H["owner"], json={"expected_delivery": str(date.today() - timedelta(days=3))})
    assert deadline_scan()["delayed"] == 1
    kinds = [n["kind"] for n in client.get("/notifications", headers=H["owner"]).json()]
    assert "deadline_near" in kinds and "order_delayed" in kinds


# ------------------------------------------------------------------ websocket
def token_of(h):
    return h["Authorization"].split()[1]


def test_websocket_rejects_bad_token(client):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws?token=nope") as ws:
            ws.receive_text()


def test_websocket_broadcasts_after_commit_and_filters_by_permission(client, H, F):
    uid, wh = mk_worker(client, H, "erin")
    st = steps_of(client, H, F["comps"][0]["id"])["Designing"]
    client.post(f"/tasks/{st['id']}/assign", headers=H["admin"], json={"assignee_id": uid})
    with client.websocket_connect(f"/ws?token={token_of(H['owner'])}") as owner_ws, \
         client.websocket_connect(f"/ws?token={token_of(wh)}") as worker_ws:
        client.post(f"/tasks/{st['id']}/progress", headers=wh, json={"completed": 3})
        events = []
        for _ in range(6):
            m = owner_ws.receive_json()
            events.append(m["event"])
            if m["event"] == "production.updated":
                assert m["payload"]["completed"] == 3 and m["payload"]["pending"] == 7
                break
        assert "production.updated" in events
        # a failed (rolled back) request must NOT broadcast anything
        bad = client.post(f"/tasks/{st['id']}/progress", headers=wh, json={"completed": 99})
        assert bad.status_code == 409
        # inventory events need inventory.read; the worker lacks it, so its next message is just our pong
        client.post(f"/inventory/{F['stock']['id']}/transactions", headers=H["admin"], json={"kind": "add", "quantity": "1"})
        worker_ws.send_text("ping")
        got = []
        while True:
            m = worker_ws.receive_text()
            got.append(m)
            if m == "pong":
                break
        assert not any("inventory.changed" in g for g in got)
        owner_events = []
        owner_ws.send_text("ping")
        while True:
            m = owner_ws.receive_text()
            if m == "pong":
                break
            owner_events.append(m)
        assert any("inventory.changed" in e for e in owner_events)
        assert not any('"completed": 99' in e for e in owner_events)


def test_websocket_deactivated_user_cannot_connect(client, H, users):
    from starlette.websockets import WebSocketDisconnect
    tok = token_of(H["employee"])
    client.post(f"/users/{users['employee'].id}/deactivate", headers=H["owner"])
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws?token={tok}") as ws:
            ws.receive_text()


# ------------------------------------------------------------------ dashboard & gamification
def test_owner_dashboard_numbers(client, H, F):
    design_some(client, H, F)
    d = client.get("/dashboard/owner", headers=H["owner"]).json()
    assert d["active_orders"] == 1 and d["total_components"] == 2
    assert d["components_in_production"] == 1 and d["pending_components"] == 1 and d["completed_components"] == 0
    assert d["employee_activity_today"][0]["completed"] == 4
    assert client.get("/dashboard/owner", headers=H["employee"]).status_code == 403
    by = {k: client.get(f"/dashboard/progress?by={k}", headers=H["owner"]).json()
          for k in ("order", "company", "suborder", "component", "employee", "stage")}
    assert by["order"][0]["label"] == "1001" and by["company"][0]["label"] == "Company X"
    assert by["stage"][0]["stage"] == "Designing" and by["stage"][0]["completed"] == 4
    assert by["employee"][0]["name"] == "Dave"
    assert client.get("/dashboard/progress?by=nonsense", headers=H["owner"]).status_code == 422


def test_inventory_shortage_appears_on_dashboard(client, H, F):
    client.patch(f"/inventory/{F['stock']['id']}", headers=H["admin"], json={"min_stock": "100"})
    d = client.get("/dashboard/owner", headers=H["owner"]).json()
    assert d["inventory"]["low_stock_count"] == 1


def test_my_stats_and_leaderboard(client, H, F):
    uid, wh, _ = design_some(client, H, F)
    s = client.get("/me/stats", headers=wh).json()
    assert s["today_completed"] == 4 and s["tasks"]["current"] == 1 and s["xp"] > 0 and s["streak_days"] == 1
    assert any(a["code"] == "first_task" for a in s["achievements"])
    lb = client.get("/leaderboard?period=week", headers=H["employee"]).json()
    assert lb[0]["name"] == "Dave" and lb[0]["rank"] == 1
    assert client.get("/leaderboard?period=bogus", headers=H["employee"]).status_code == 422


# ------------------------------------------------------------------ reports
@pytest.mark.parametrize("kind", ["daily", "weekly", "monthly", "order-completion", "employee-performance",
                                  "inventory-consumption", "material-wastage", "machine-downtime", "delayed-orders"])
def test_every_report_in_every_format(client, H, F, kind):
    design_some(client, H, F)
    j = client.get(f"/reports/{kind}", headers=H["owner"])
    assert j.status_code == 200 and {"title", "columns", "rows"} <= set(j.json())
    x = client.get(f"/reports/{kind}?format=xlsx", headers=H["owner"])
    assert x.content[:2] == b"PK" and load_workbook(io.BytesIO(x.content)).active.max_row >= 1
    p = client.get(f"/reports/{kind}?format=pdf", headers=H["owner"])
    assert p.content[:4] == b"%PDF"


def test_report_content_and_filters(client, H, F):
    design_some(client, H, F, n=4)
    rows = client.get("/reports/daily", headers=H["owner"]).json()["rows"]
    assert rows[0][1] == "Designing" and rows[0][2] == 4
    other = client.post("/companies", headers=H["owner"], json={"name": "Other Co"}).json()
    assert client.get(f"/reports/daily?company_id={other['id']}", headers=H["owner"]).json()["rows"] == []
    assert client.get("/reports/daily", headers=H["employee"]).status_code == 403
    assert client.get("/reports/nope", headers=H["owner"]).status_code == 404


# ------------------------------------------------------------------ import
def xlsx(rows):
    wb = Workbook(); ws = wb.active
    for r in rows:
        ws.append(r)
    b = io.BytesIO(); wb.save(b)
    return b.getvalue()


HDR = ["order_number", "company", "suborder_number", "component_name", "quantity", "drawing_number", "material",
       "thickness_mm", "length_mm", "width_mm", "delivery_date", "priority", "order_expected_delivery"]


def post_import(client, h, data, name="x.xlsx", **form):
    return client.post("/import/orders", headers=h, files={"file": (name, data)}, data=form)


def test_import_valid_file_creates_hierarchy_with_workflows(client, H, F):
    data = xlsx([HDR, ["2001", "Company X", "2001-A", "Plate", 4, "D1", "SS304", 3, 800, 400, "2026-12-30", 1, "2027-01-05"],
                 ["2001", "Company X", "2001-A", "Plate 2", 6, "D2", "SS304", 3, 800, 400, None, None, None],
                 ["2001", "Company X", "2001-B", "Flange", 2, "D3", None, None, None, None, None, None, None]])
    r = post_import(client, H["admin"], data)
    assert r.status_code == 200 and r.json()["imported"] == {"orders": 1, "suborders": 2, "components": 3}
    o = client.get("/orders?search=2001", headers=H["admin"]).json()[0]
    assert o["components"] == 3 and str(o["expected_delivery"]) == "2027-01-05"
    c = client.get(f"/components?order_id={o['id']}", headers=H["admin"]).json()[0]
    assert len(client.get(f"/components/{c['id']}", headers=H["admin"]).json()["steps"]) == 7


def test_import_reports_every_bad_row_and_saves_nothing(client, H, F):
    data = xlsx([HDR, ["3001", "Company X", "3001-A", "OK", 4, "", "SS304", 3, 1, 1, None, None, None],
                 ["3001", "Company X", "3001-A", "", 4, "", "SS304", 3, 1, 1, None, None, None],
                 ["3001", "Ghost Co", "3001-A", "X", 0, "", "Unobtainium", -2, 1, 1, "31/12/2026", 9, None]])
    r = post_import(client, H["admin"], data)
    assert r.status_code == 422
    msgs = {(e["row"], e["error"]) for e in r.json()["errors"]}
    assert (3, "component_name is required") in msgs
    assert any(row == 4 and "quantity" in m for row, m in msgs) and any(row == 4 and "material" in m for row, m in msgs)
    assert any(row == 4 and "company" in m for row, m in msgs) and any(row == 4 and "dates" in m for row, m in msgs)
    assert client.get("/orders?search=3001", headers=H["admin"]).json() == []


def test_import_dry_run_duplicates_missing_columns_csv_and_permissions(client, H, F):
    good = xlsx([HDR, ["4001", "Company X", "4001-A", "P", 1, "", None, None, None, None, None, None, None]])
    r = post_import(client, H["admin"], good, dry_run="true")
    assert r.status_code == 200 and r.json()["dry_run"] is True
    assert client.get("/orders?search=4001", headers=H["admin"]).json() == []
    assert post_import(client, H["admin"], good).status_code == 200
    assert post_import(client, H["admin"], good).status_code == 422                       # already exists
    assert post_import(client, H["admin"], xlsx([["order_number"], ["1"]])).status_code == 422
    csv = b"order_number,company,suborder_number,component_name,quantity\n5001,New Co,5001-A,Pin,3\n"
    assert post_import(client, H["admin"], csv, "x.csv").status_code == 422               # unknown company
    assert post_import(client, H["admin"], csv, "x.csv", create_missing_companies="true").status_code == 200
    assert post_import(client, H["employee"], good).status_code == 403
    assert post_import(client, H["admin"], b"MZ", "evil.exe").status_code == 415
    t = client.get("/import/template", headers=H["admin"])
    assert t.content[:2] == b"PK"


# ------------------------------------------------------------------ files
def up(client, h, owner_type, owner_id, name, content, ctype="application/octet-stream"):
    return client.post("/attachments", headers=h, data={"owner_type": owner_type, "owner_id": owner_id},
                       files={"file": (name, content, ctype)})


def test_file_upload_validation_and_download(client, H, F):
    cid = F["comps"][0]["id"]
    ok = up(client, H["admin"], "component", cid, "../../drawing.pdf", b"%PDF-1.4 fake")
    assert ok.status_code == 201 and ok.json()["filename"] == "drawing.pdf"       # path parts stripped
    assert up(client, H["admin"], "component", cid, "evil.exe", b"MZ").status_code == 415
    assert up(client, H["admin"], "component", cid, "fake.pdf", b"not a pdf").status_code == 415
    assert up(client, H["admin"], "component", cid, "empty.txt", b"").status_code == 422
    assert up(client, H["admin"], "bogus", cid, "a.txt", b"hi").status_code == 422
    assert up(client, H["employee"], "component", cid, "a.txt", b"hi").status_code == 403
    d = client.get(f"/attachments/{ok.json()['id']}/download", headers=H["employee"])
    assert d.status_code == 200 and d.content == b"%PDF-1.4 fake"
    assert client.get(f"/attachments/{ok.json()['id']}/download").status_code == 401
    assert client.get(f"/attachments?owner_type=component&owner_id={cid}", headers=H["employee"]).json()[0]["filename"] == "drawing.pdf"
    assert client.delete(f"/attachments/{ok.json()['id']}", headers=H["admin"]).status_code == 204
    assert client.get(f"/attachments/{ok.json()['id']}/download", headers=H["admin"]).status_code == 404


def test_assigned_worker_may_attach_to_own_task_only(client, H, F):
    uid, wh, st = design_some(client, H, F)
    assert up(client, wh, "component_process", st["id"], "note.txt", b"photo of part").status_code == 201
    other = steps_of(client, H, F["comps"][1]["id"])["Designing"]
    assert up(client, wh, "component_process", other["id"], "note.txt", b"x").status_code == 403
