from datetime import date, timedelta
from decimal import Decimal as D
import pytest
from tests.conftest import login
from tests.test_integration import mk_worker, setup_factory, steps_of
import pytest as _pytest_legacy
pytestmark = _pytest_legacy.mark.usefixtures("legacy_xp")   # these tests verify the per-piece XP modes


@pytest.fixture()
def F(client, H):
    return setup_factory(client, H, n_components=3, qty=10, sheets=50)


@pytest.fixture()
def W(client, H):
    return {n: mk_worker(client, H, n) for n in ("alice", "bob")}


def step(client, H, F, i, name):
    return steps_of(client, H, F["comps"][i]["id"])[name]


def assign(client, H, sid, uid, machine=None):
    r = client.post(f"/tasks/{sid}/assign", headers=H["admin"], json={"assignee_id": uid, "machine_id": machine})
    assert r.status_code == 200, r.text


def prog(client, hdr, sid, **kw):
    return client.post(f"/tasks/{sid}/progress", headers=hdr, json=kw)


def ready_designing(client, H, F, W, i=0):
    s = step(client, H, F, i, "Designing")
    assign(client, H, s["id"], W["alice"][0])
    return s["id"], W["alice"][1]


def test_progress_math_example_from_spec(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    # required 10 -> previously 4, newly 2 => completed 6, remaining 4, 60%
    assert prog(client, ah, sid, completed=4).status_code == 200
    r = prog(client, ah, sid, completed=2).json()["task"]
    assert (r["completed_qty"], r["pending_qty"], r["status"]) == (6, 4, "partially_completed")
    assert round(100 * r["completed_qty"] / r["required_qty"]) == 60


def test_overproduction_blocked_unless_authorised(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    assert prog(client, ah, sid, completed=11).status_code == 409
    assert prog(client, ah, sid, completed=11, override_overproduction=True).status_code == 409  # worker lacks permission
    # give the worker the permission via the owner-editable role grants
    roles = {r["name"]: r for r in client.get("/roles", headers=H["owner"]).json()}
    perms = roles["employee"]["permissions"] + ["production.overproduce"]
    client.put(f"/roles/{roles['employee']['id']}/permissions", headers=H["owner"], json={"permissions": perms})
    r = prog(client, ah, sid, completed=11, override_overproduction=True)
    assert r.status_code == 200 and r.json()["task"]["completed_qty"] == 11


def test_rejected_pieces_remake_vs_subtract(client, H, F, W):
    # REMAKE (default): rejects stay in the target, pending unchanged
    a, ah = ready_designing(client, H, F, W, 0)
    r = prog(client, ah, a, completed=6, rejected=2, rejection_mode="remake").json()["task"]
    assert (r["completed_qty"], r["rejected_qty"], r["pending_qty"], r["effective_required"]) == (6, 2, 4, 10)
    # SUBTRACT: rejects leave the target for good
    b = step(client, H, F, 1, "Designing")
    assign(client, H, b["id"], W["alice"][0])
    r = prog(client, ah, b["id"], completed=6, rejected=2, rejection_mode="subtract").json()["task"]
    assert (r["completed_qty"], r["rejected_qty"], r["pending_qty"], r["effective_required"]) == (6, 2, 2, 8)
    assert prog(client, ah, b["id"], completed=2).json()["task"]["status"] == "completed"
    # the write-off also lowers the downstream target (those 2 pieces can never arrive)
    nest = step(client, H, F, 1, "Nesting")
    assert nest["effective_required"] == 8 and nest["pending_qty"] == 8


def test_worker_cannot_touch_unassigned_task(client, H, F, W):
    sid, _ = ready_designing(client, H, F, W)
    assert prog(client, W["bob"][1], sid, completed=1).status_code == 403
    assert client.post(f"/tasks/{sid}/start", headers=W["bob"][1]).status_code == 403
    assert client.post(f"/tasks/{sid}/assign", headers=W["alice"][1], json={"assignee_id": W["bob"][0]}).status_code == 403
    assert prog(client, H["admin"], sid, completed=1).status_code == 200  # admin (update_any) may


def test_dependency_blocks_then_admin_override_allows(client, H, F, W):
    nest = step(client, H, F, 0, "Nesting")
    assign(client, H, nest["id"], W["bob"][0])
    r = prog(client, W["bob"][1], nest["id"], completed=1)
    assert r.status_code == 409 and "Designing" in r.text
    assert client.post(f"/components/{F['comps'][0]['id']}/workflow/steps/{nest['id']}/override", headers=H["admin"],
                       json={"reason": "design approved verbally"}).status_code == 200
    assert prog(client, W["bob"][1], nest["id"], completed=1).status_code == 200
    hist = client.get(f"/components/{F['comps'][0]['id']}/workflow/history", headers=H["owner"]).json()
    assert hist[-1]["action"] == "override" and hist[-1]["detail"]["reason"] == "design approved verbally"


def test_override_needs_permission(client, H, F, W):
    nest = step(client, H, F, 0, "Nesting")
    r = client.post(f"/components/{F['comps'][0]['id']}/workflow/steps/{nest['id']}/override", headers=H["employee"],
                    json={"reason": "please"})
    assert r.status_code == 403


def test_piecewise_flow_allows_only_finished_pieces_downstream(client, H, F, W):
    nest_p = next(p for p in client.get("/processes", headers=H["owner"]).json() if p["name"] == "Nesting")
    client.patch(f"/processes/{nest_p['id']}", headers=H["owner"], json={"config": {"flow": "piecewise"}})
    # components created BEFORE the change still read the live process config, so this applies immediately
    d, ah = ready_designing(client, H, F, W)
    nest = step(client, H, F, 0, "Nesting")
    assign(client, H, nest["id"], W["bob"][0])
    assert prog(client, W["bob"][1], nest["id"], completed=1).status_code == 409  # nothing designed yet
    prog(client, ah, d, completed=4)
    assert prog(client, W["bob"][1], nest["id"], completed=4).status_code == 200
    r = prog(client, W["bob"][1], nest["id"], completed=1)
    assert r.status_code == 409 and "arrived" in r.text


def test_hold_block_and_resume(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    assert client.post(f"/tasks/{sid}/hold", headers=ah, json={"on": True, "reason": "waiting for drawing"}).json()["status"] == "on_hold"
    assert prog(client, ah, sid, completed=1).status_code == 409
    assert client.post(f"/tasks/{sid}/hold", headers=ah, json={"on": False}).status_code == 200
    assert client.post(f"/tasks/{sid}/block", headers=ah, json={"blocked": True}).status_code == 422  # reason required
    assert client.post(f"/tasks/{sid}/block", headers=ah, json={"blocked": True, "reason": "no material"}).json()["status"] == "blocked"
    n = client.get("/notifications", headers=H["admin"]).json()
    assert any(x["kind"] == "task_blocked" for x in n)
    assert client.post(f"/tasks/{sid}/block", headers=ah, json={"blocked": False}).status_code == 200
    assert prog(client, ah, sid, completed=1).status_code == 200


def test_faulty_machine_blocks_recording_until_fixed(client, H, F, W):
    for s in ("Designing", "Nesting", "Programming"):
        for i in range(1):
            st = step(client, H, F, i, s)
            assign(client, H, st["id"], W["alice"][0])
            assert prog(client, W["alice"][1], st["id"], completed=10).status_code == 200
    laser = step(client, H, F, 0, "Laser Cutting")
    assign(client, H, laser["id"], W["bob"][0], F["laser"]["id"])
    assert client.post(f"/machines/{F['laser']['id']}/report-fault", headers=W["bob"][1], json={"reason": "lens cracked"}).status_code == 200
    assert prog(client, W["bob"][1], laser["id"], completed=2).status_code == 409
    assert any(n["kind"] == "machine_fault" for n in client.get("/notifications", headers=H["admin"]).json())
    client.post(f"/machines/{F['laser']['id']}/status", headers=H["admin"], json={"status": "operational"})
    assert prog(client, W["bob"][1], laser["id"], completed=2).status_code == 200
    hist = client.get(f"/machines/{F['laser']['id']}/history", headers=H["admin"]).json()
    assert len(hist["downtime"]) == 1 and hist["downtime"][0]["ended_at"] is not None


def test_bulk_atomic_rolls_back_everything_and_reports_all_errors(client, H, F, W):
    ids = []
    for i in range(3):
        s = step(client, H, F, i, "Designing")
        assign(client, H, s["id"], W["alice"][0])
        ids.append(s["id"])
    items = [{"step_id": ids[0], "completed": 5}, {"step_id": ids[1], "completed": 99}, {"step_id": ids[2], "completed": 99}]
    r = client.post("/tasks/bulk-progress", headers=W["alice"][1], json={"items": items, "atomic": True})
    assert r.status_code == 422 and len(r.json()["detail"]["errors"]) == 2
    assert step(client, H, F, 0, "Designing")["completed_qty"] == 0   # first (valid) item was rolled back too
    r = client.post("/tasks/bulk-progress", headers=W["alice"][1], json={"items": items, "atomic": False})
    assert r.status_code == 200 and (r.json()["saved"], r.json()["failed"]) == (1, 2)
    assert step(client, H, F, 0, "Designing")["completed_qty"] == 5


def test_offline_sync_replay_is_idempotent_and_reports_conflicts(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    ops = [{"client_op_id": "ph1-0001", "type": "progress", "task_id": sid, "data": {"completed": 4}},
           {"client_op_id": "ph1-0002", "type": "progress", "task_id": sid, "data": {"completed": 99}},
           {"client_op_id": "ph1-0003", "type": "issue", "task_id": sid, "data": {"kind": "quality", "description": "scratches"}}]
    r1 = client.post("/sync/batch", headers=ah, json={"ops": ops}).json()["results"]
    assert [x["result"] for x in r1] == ["applied", "rejected", "applied"]
    assert "Overproduction" in r1[1]["reason"]
    # the phone lost the response and sends the SAME batch again: nothing is applied twice
    r2 = client.post("/sync/batch", headers=ah, json={"ops": ops}).json()["results"]
    assert r2[0]["result"] == "duplicate"
    assert step(client, H, F, 0, "Designing")["completed_qty"] == 4
    # v4.1: the admin reassigned the task while the phone was offline. Work that was really done must NOT be thrown away: Alice is
    # still an eligible member of the department, so her late update is applied (and she stays on record as a participant).
    assign(client, H, sid, W["bob"][0])
    r3 = client.post("/sync/batch", headers=ah, json={"ops": [
        {"client_op_id": "ph1-0004", "type": "progress", "task_id": sid, "data": {"completed": 1}}]}).json()["results"]
    assert r3[0]["result"] == "applied"
    assert step(client, H, F, 0, "Designing")["completed_qty"] == 5


def test_negative_correction_needs_admin_and_note(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    prog(client, ah, sid, completed=5)
    assert prog(client, ah, sid, completed=-2, note="typo").status_code == 422          # worker may not
    assert prog(client, H["admin"], sid, completed=-2).status_code == 422           # note required
    r = prog(client, H["admin"], sid, completed=-2, note="entered 5, was 3")
    assert r.status_code == 200 and r.json()["task"]["completed_qty"] == 3


def test_deactivated_worker_loses_access_but_history_stays(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    prog(client, ah, sid, completed=3)
    client.post(f"/users/{W['alice'][0]}/deactivate", headers=H["owner"])
    assert prog(client, ah, sid, completed=1).status_code == 401
    logs = client.get(f"/tasks/{sid}/logs", headers=H["admin"]).json()
    assert len(logs) == 1 and logs[0]["user_id"] == W["alice"][0]


def test_xp_depends_on_quality_not_just_quantity(client, H, F, W):
    a, ah = ready_designing(client, H, F, W, 0)
    b = step(client, H, F, 1, "Designing")
    assign(client, H, b["id"], W["bob"][0])
    xp_clean = prog(client, ah, a, completed=8).json()["xp_awarded"]
    xp_messy = prog(client, W["bob"][1], b["id"], completed=8, rejected=8).json()["xp_awarded"]
    assert xp_clean > xp_messy > 0
    # production quantities are identical either way: XP never alters records
    assert step(client, H, F, 0, "Designing")["completed_qty"] == step(client, H, F, 1, "Designing")["completed_qty"] == 8


def test_removing_a_step_with_progress_is_refused_but_unstarted_is_fine(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    prog(client, ah, sid, completed=1)
    cid = F["comps"][0]["id"]
    assert client.delete(f"/components/{cid}/workflow/steps/{sid}", headers=H["admin"]).status_code == 409
    buff = step(client, H, F, 0, "Buffing")
    assert client.delete(f"/components/{cid}/workflow/steps/{buff['id']}", headers=H["admin"]).status_code == 200
    assert "Buffing" not in steps_of(client, H, cid)


def test_adding_a_brand_new_process_needs_no_code_change(client, H, F, W):
    r = client.post("/processes", headers=H["owner"], json={"name": "Powder Coating", "is_optional": True, "is_default": False,
                                                            "complexity": 4})
    assert r.status_code == 201
    cid = F["comps"][0]["id"]
    assert client.post(f"/components/{cid}/workflow/steps", headers=H["admin"], json={"process_id": r.json()["id"]}).status_code == 201
    assert "Powder Coating" in steps_of(client, H, cid)
    assert client.post("/processes", headers=H["admin"], json={"name": "Deburring"}).status_code == 201  # admin has workflow.configure


def test_duplicate_order_new_ids_adjusted_quantities_and_shifted_dates(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    prog(client, ah, sid, completed=5)  # progress on the source must NOT carry over
    first_comp = F["comps"][0]["id"]
    new_date = str(date.today() + timedelta(days=40))
    r = client.post(f"/orders/{F['order']['id']}/duplicate", headers=H["admin"], json={
        "new_order_number": "1002", "expected_delivery": new_date, "quantity_multiplier": "2",
        "quantity_overrides": {str(first_comp): 7}})
    assert r.status_code == 201, r.text
    new = r.json()
    assert new["order_number"] == "1002" and new["status"] == "open" and new["completed"] == 0
    assert new["suborders"][0]["suborder_number"] == "1002-A"
    comps = client.get(f"/components?order_id={new['id']}", headers=H["admin"]).json()
    assert sorted(c["required_qty"] for c in comps) == [7, 20, 20]
    nid = new["component_id_map"][str(first_comp)]
    steps = client.get(f"/components/{nid}", headers=H["admin"]).json()["steps"]
    assert all(s["completed_qty"] == 0 and s["status"] == "not_started" and s["assigned_user_id"] is None for s in steps)
    assert all(s["required_qty"] == 7 for s in steps)
    assert str(comps[0]["delivery_date"]) > str(date.today() + timedelta(days=25))  # dates moved with the order
    assert client.post(f"/orders/{F['order']['id']}/duplicate", headers=H["admin"], json={"new_order_number": "1002"}).status_code == 409
    assert client.post(f"/orders/{F['order']['id']}/duplicate", headers=H["employee"], json={"new_order_number": "9"}).status_code == 403
