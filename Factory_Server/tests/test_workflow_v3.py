"""v3.0 dynamic workflow (skip/not-required with reason, handover quantities) and role workspaces."""
import pytest
from sqlalchemy import select
from tests.test_integration import mk_worker, setup_factory, steps_of
from tests.test_production import F, W, assign, prog, ready_designing, step  # noqa: F401  (shared fixtures/helpers)


def pid(client, H, name):
    return next(p["id"] for p in client.get("/processes", headers=H["owner"]).json() if p["name"] == name)


def add_bending(client, H, cid):
    r = client.post(f"/components/{cid}/workflow/steps", headers=H["owner"], json={"process_id": pid(client, H, "Bending")})
    assert r.status_code == 201, r.text


def req(client, H, cid, sid, requirement, reason="", who="owner"):
    return client.put(f"/components/{cid}/workflow/steps/{sid}/requirement", headers=H[who],
                      json={"requirement": requirement, "reason": reason})


def test_skip_needs_reason_and_is_not_production(client, H, F):
    cid = F["comps"][0]["id"]
    add_bending(client, H, cid)
    b = steps_of(client, H, cid)["Bending"]
    assert req(client, H, cid, b["id"], "skipped").status_code == 422                       # reason mandatory
    assert req(client, H, cid, b["id"], "bogus", "x").status_code == 422
    assert req(client, H, cid, b["id"], "skipped", "Customer cancelled bend", who="employee").status_code == 403
    r = req(client, H, cid, b["id"], "skipped", "Customer cancelled bend")
    assert r.status_code == 200
    b2 = {s["process"]: s for s in r.json()["steps"]}["Bending"]
    assert b2["requirement"] == "skipped" and b2["skip_reason"] == "Customer cancelled bend" and not b2["is_enabled"]
    assert b2["completed_qty"] == 0 and r.json()["completed_qty"] == 0                     # nothing counted as work
    hist = client.get(f"/components/{cid}/workflow/history", headers=H["owner"]).json()
    assert any(h["action"] == "requirement_skipped" and h["detail"]["reason"] == "Customer cancelled bend" for h in hist)
    assert any(l["action"] == "workflow.requirement" for l in client.get("/audit", headers=H["owner"]).json())


def test_not_required_and_restore(client, H, F):
    cid = F["comps"][0]["id"]
    bu = steps_of(client, H, cid)["Buffing"]
    r = req(client, H, cid, bu["id"], "not_required")
    assert {s["process"]: s for s in r.json()["steps"]}["Buffing"]["requirement"] == "not_required"
    r = req(client, H, cid, bu["id"], "required")
    s = {s["process"]: s for s in r.json()["steps"]}["Buffing"]
    assert s["requirement"] == "required" and s["is_enabled"] and s["skip_reason"] == ""


def test_next_required_stage_becomes_the_dependency(client, H, F):
    """Skipping Programming: Laser Cutting waits for the previous REQUIRED step (Nesting), not for the skipped one."""
    cid = F["comps"][0]["id"]
    st = steps_of(client, H, cid)
    req(client, H, cid, st["Programming"]["id"], "skipped", "Not needed for this part")
    after = steps_of(client, H, cid)
    assert after["Programming"]["requirement"] == "skipped"
    assert "Nesting" in after["Laser Cutting"]["blocked_reason"] and "Programming" not in after["Laser Cutting"]["blocked_reason"]


def test_step_with_production_cannot_be_skipped(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    assert prog(client, ah, sid, completed=1).status_code == 200
    cid = F["comps"][0]["id"]
    r = req(client, H, cid, sid, "skipped", "oops")
    assert r.status_code == 409 and "production" in r.text


def test_partial_quantity_handover_view(client, H, F, W):
    nest_p = pid(client, H, "Nesting")
    client.patch(f"/processes/{nest_p}", headers=H["owner"], json={"config": {"flow": "piecewise"}})
    d, ah = ready_designing(client, H, F, W)
    cid = F["comps"][0]["id"]
    nest = step(client, H, F, 0, "Nesting")
    assign(client, H, nest["id"], W["bob"][0])
    prog(client, ah, d, completed=4)
    prog(client, W["bob"][1], nest["id"], completed=3)
    h = {s["process"]: s for s in client.get(f"/workspaces/handover/{cid}", headers=H["owner"]).json()["steps"]}
    assert h["Nesting"]["received_qty"] == 4 and h["Nesting"]["completed"] == 3 and h["Nesting"]["available_now"] == 1
    assert prog(client, W["bob"][1], nest["id"], completed=2).status_code == 409           # only 1 more has arrived
    prog(client, ah, d, completed=2)
    h = {s["process"]: s for s in client.get(f"/workspaces/handover/{cid}", headers=H["owner"]).json()["steps"]}
    assert h["Nesting"]["available_now"] == 3                                               # remaining pieces stay pending


@pytest.fixture()
def crew(client, H, F):
    """alice = Bender, carl = Laser operator; component 0 needs bending, component 1 does not."""
    jt = {}
    for name, proc in (("Bender", "Bending"), ("Laser Operator", "Laser Cutting")):
        r = client.post("/job-titles", headers=H["admin"], json={"name": name, "process_ids": [pid(client, H, proc)]})
        assert r.status_code == 201, r.text
        jt[name] = r.json()["id"]
    people = {}
    for n, title in (("alice", "Bender"), ("carl", "Laser Operator")):
        uid, hdr = mk_worker(client, H, n)
        assert client.patch(f"/users/{uid}", headers=H["admin"], json={"job_title_id": jt[title]}).status_code == 200
        people[n] = (uid, hdr)
    add_bending(client, H, F["comps"][0]["id"])
    return {"jt": jt, "people": people}


def test_bender_sees_only_components_that_need_bending(client, H, F, crew):
    _, ah = crew["people"]["alice"]
    assert [w["key"] for w in client.get("/workspaces/mine", headers=ah).json()] == ["bender"]
    jobs = client.get("/workspaces/bender/jobs", headers=ah).json()
    assert [j["component"]["id"] for j in jobs] == [F["comps"][0]["id"]]                   # comps 1,2 have no bending step
    j = jobs[0]
    assert j["process"] == "Bending" and j["can_start"] is False and j["qty"]["available_now"] == 0
    assert j["qty"]["required"] == 10 and j["order"]["order_number"] == "1001"
    assert j["drawing"]["state"] == "no_drawing_linked" and "No drawing" in j["drawing"]["message"]
    # skipping bending removes it from the bender's list
    b = steps_of(client, H, F["comps"][0]["id"])["Bending"]
    req(client, H, F["comps"][0]["id"], b["id"], "skipped", "No bend on this revision")
    assert client.get("/workspaces/bender/jobs", headers=ah).json() == []


def test_workspace_access_is_limited_and_multi_role_switcher(client, H, F, crew):
    aid, ah = crew["people"]["alice"]
    assert client.get("/workspaces/laser/jobs", headers=ah).status_code == 403
    assert client.get("/workspaces/cad/jobs", headers=ah).status_code == 403
    # a second authorised role adds a workspace
    r = client.put(f"/workspaces/users/{aid}/titles", headers=H["admin"], json={"job_title_ids": [crew["jt"]["Laser Operator"]]})
    assert r.status_code == 200
    assert [w["key"] for w in client.get("/workspaces/mine", headers=ah).json()] == ["bender", "laser"]
    assert client.get("/workspaces/laser/jobs", headers=ah).status_code == 200
    assert client.put(f"/workspaces/users/{aid}/titles", headers=H["employee"], json={"job_title_ids": []}).status_code == 403
    assert client.put(f"/workspaces/users/{aid}/titles", headers=H["admin"], json={"job_title_ids": [99999]}).status_code == 422
    # managers see every configured workspace
    keys = {w["key"] for w in client.get("/workspaces/mine", headers=H["admin"]).json()}
    assert {"cad", "laser", "bender", "buffer", "packager", "transporter"} <= keys


def test_laser_jobs_show_material_and_assigned_worker_gets_job(client, H, F, crew):
    cid_, ch = crew["people"]["carl"]
    jobs = client.get("/workspaces/laser/jobs", headers=ch).json()
    assert len(jobs) == 3 and all(j["process"] == "Laser Cutting" for j in jobs)
    c0 = jobs[0]["component"]
    assert c0["material"] == "SS304" and c0["thickness_mm"] is not None and c0["length_mm"] is not None


def test_migration_0012_roundtrip(client, H, F):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text
    from app.core.db import engine
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0011")
    with engine.begin() as c:
        assert c.execute(text("select count(*) from components")).scalar() == 3
        assert c.execute(text("select to_regclass('employee_job_titles')")).scalar() is None
    command.upgrade(cfg, "head")
    with engine.begin() as c:
        assert c.execute(text("select count(*) from components")).scalar() == 3
        assert c.execute(text("select workspace from processes where name='Bending'")).scalar() == "bender"
