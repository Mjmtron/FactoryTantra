"""v4.1 shared department work. Owner's rule: work must never be stuck on one person, and everyone who actually worked is on record.
(XP rules are tested separately.)"""
from sqlalchemy import select
from app.core.db import SessionLocal
from app.models import AuditLog
from app.models.production import TaskParticipant
from tests.test_integration import setup_factory, steps_of
from tests.test_staff import employee, title
from tests.test_v31_order_flow import F, steps  # noqa: F401  (F is a fixture)


def team(client, H):
    """3 designers (A, B, C) + 1 designer D who joins later + 1 laser operator from another department."""
    client.put("/settings/auto-assign", headers=H["admin"], json={"enabled": False})
    td = title(client, H, "Designer", ["Designing"])
    people = {n: employee(client, H, n, td) for n in ("dea", "deb", "dec", "ded")}
    lz = employee(client, H, "laserop", title(client, H, "Laser Op", ["Laser Cutting"]))
    return people, lz


def logs(client, H, tid):
    return client.get(f"/tasks/{tid}/logs", headers=H["admin"]).json()


def test_department_task_is_visible_to_every_member_and_never_locks(client, H):
    F = setup_factory(client, H, n_components=1, qty=30, sheets=10)
    P, lz = team(client, H)
    tid = steps_of(client, H, F["comps"][0]["id"])["Designing"]["id"]
    for n in ("dea", "deb", "dec", "ded"):
        assert tid in [t["task_id"] for t in client.get("/tasks/available", headers=P[n][1]).json()]
    # Monday: A takes it and does 15
    a, b, c = P["dea"], P["deb"], P["dec"]
    assert client.post(f"/tasks/{tid}/claim", headers=a[1]).json()["assigned_user_id"] == a[0]
    assert client.post(f"/tasks/{tid}/progress", headers=a[1], json={"completed": 15}).status_code == 200
    # the task is STILL available to the others (shared), flagged as such
    row = [t for t in client.get("/tasks/available", headers=b[1]).json() if t["task_id"] == tid][0]
    assert row["shared"] is True and row["participants"] == 1
    assert tid not in [t["task_id"] for t in client.get("/tasks/available", headers=a[1]).json()]   # A has it in "my work"
    # Tuesday: A is absent. B continues WITHOUT being assigned and without pressing join.
    assert client.post(f"/tasks/{tid}/progress", headers=b[1], json={"completed": 10}).status_code == 200
    # Wednesday: C finishes and completes
    assert client.post(f"/tasks/{tid}/complete", headers=c[1]).status_code == 409          # 5 still pending
    assert client.post(f"/tasks/{tid}/progress", headers=c[1], json={"completed": 5}).status_code == 200
    r = client.post(f"/tasks/{tid}/complete", headers=c[1])
    assert r.status_code == 200 and r.json()["status"] == "completed"
    # everyone is a participant and sees who did what
    for who in (a, b, c):
        ps = client.get(f"/tasks/{tid}/participants", headers=who[1]).json()
        assert {(p["name"], p["completed"]) for p in ps} == {("Dea", 15), ("Deb", 10), ("Dec", 5)}
    ps = {p["user_id"]: p for p in client.get(f"/tasks/{tid}/participants", headers=H["admin"]).json()}
    assert ps[a[0]]["is_lead"] and ps[a[0]]["joined_via"] == "claim" and ps[b[0]]["joined_via"] == "first_update"
    # append-only history: three rows, three different people, in order, with names
    lg = logs(client, H, tid)
    assert [(x["employee"], x["completed"]) for x in lg] == [("Dea", 15), ("Deb", 10), ("Dec", 5)]
    assert all(x["employee_id"] and x["task_id"] == tid and x["department"] == "Designing" for x in lg)
    assert lg[0]["status_before"] is None and lg[1]["status_before"] == lg[0]["status_after"]               # previous -> new status chain
    for who in (a, b, c):                                                                                      # participants read the history too
        assert [x["employee"] for x in client.get(f"/tasks/{tid}/logs", headers=who[1]).json()] == ["Dea", "Deb", "Dec"]
    # mine lists include shared tasks for all three
    for who in (a, b, c):
        assert tid in [t["task_id"] for t in client.get("/tasks/mine", headers=who[1], params={"include_done": True}).json()]


def test_completion_is_recorded_once_and_by_the_right_person(client, H):
    F = setup_factory(client, H, n_components=1, qty=4, sheets=10)
    P, _ = team(client, H)
    tid = steps_of(client, H, F["comps"][0]["id"])["Designing"]["id"]
    assert client.post(f"/tasks/{tid}/progress", headers=P["dea"][1], json={"completed": 2}).status_code == 200
    assert client.post(f"/tasks/{tid}/progress", headers=P["deb"][1], json={"completed": 2}).status_code == 200
    # the update that logs the last pieces completes the step: B finished it, so B is the recorded completer
    assert client.get(f"/tasks/mine", headers=P["deb"][1], params={"include_done": True}).json()[0]["status"] == "completed"
    assert client.post(f"/tasks/{tid}/complete", headers=P["dec"][1]).status_code == 200      # a third person pressing complete: harmless no-op
    assert client.post(f"/tasks/{tid}/complete", headers=P["ded"][1]).status_code == 200      # accidental duplicate: harmless
    with SessionLocal() as s:
        done = s.scalars(select(AuditLog).where(AuditLog.action == "task.completed", AuditLog.entity_id == str(tid))).all()
        assert len(done) == 1 and done[0].user_id == P["deb"][0]                               # recorded once, by the person whose update completed it
        assert len(logs(client, H, tid)) == 2                                                  # earlier history untouched
        assert s.scalar(select(TaskParticipant.id).where(TaskParticipant.component_process_id == tid,
                                                         TaskParticipant.user_id == P["ded"][0])) is None   # a no-op complete is not "work"


def test_other_department_cannot_touch_the_task(client, H):
    F = setup_factory(client, H, n_components=1, qty=4, sheets=10)
    P, lz = team(client, H)
    tid = steps_of(client, H, F["comps"][0]["id"])["Designing"]["id"]
    assert client.post(f"/tasks/{tid}/progress", headers=lz[1], json={"completed": 1}).status_code == 403
    assert client.post(f"/tasks/{tid}/complete", headers=lz[1]).status_code == 403
    assert client.post(f"/tasks/{tid}/join", headers=lz[1]).status_code == 403
    assert client.get(f"/tasks/{tid}/participants", headers=lz[1]).status_code == 403
    assert client.get("/tasks/department", headers=lz[1]).json() == [] or tid not in [t["task_id"] for t in client.get("/tasks/department", headers=lz[1]).json()]
    assert logs(client, H, tid) == []


def test_no_leave_no_remove_even_after_admin_reassigns(client, H):
    F = setup_factory(client, H, n_components=1, qty=10, sheets=10)
    P, _ = team(client, H)
    a, b = P["dea"], P["deb"]
    tid = steps_of(client, H, F["comps"][0]["id"])["Designing"]["id"]
    client.post(f"/tasks/{tid}/join", headers=a[1]); client.post(f"/tasks/{tid}/join", headers=b[1])
    for method, path in (("delete", f"/tasks/{tid}/participants/{b[0]}"), ("delete", f"/tasks/{tid}/participants"),
                         ("post", f"/tasks/{tid}/leave"), ("post", f"/tasks/{tid}/unclaim"), ("post", f"/tasks/{tid}/release")):
        assert getattr(client, method)(path, headers=a[1]).status_code in (404, 405), path           # nothing to call
        assert getattr(client, method)(path, headers=H["admin"]).status_code in (404, 405), path
    # an admin reassigning the lead keeps everyone as participants
    assert client.post(f"/tasks/{tid}/assign", headers=H["admin"], json={"assignee_id": P["dec"][0]}).status_code == 200
    ps = {p["user_id"] for p in client.get(f"/tasks/{tid}/participants", headers=H["admin"]).json()}
    assert ps == {a[0], b[0], P["dec"][0]}


def test_share_with_a_colleague(client, H):
    F = setup_factory(client, H, n_components=1, qty=10, sheets=10)
    P, lz = team(client, H)
    a, d = P["dea"], P["ded"]
    tid = steps_of(client, H, F["comps"][0]["id"])["Designing"]["id"]
    assert client.post(f"/tasks/{tid}/share", headers=P["deb"][1], json={"user_id": d[0]}).status_code == 403   # B is not a participant yet
    assert client.get(f"/tasks/{tid}/colleagues", headers=P["deb"][1]).status_code == 403
    client.post(f"/tasks/{tid}/join", headers=a[1])
    assert {c["name"] for c in client.get(f"/tasks/{tid}/colleagues", headers=a[1]).json()} == {"Deb", "Dec", "Ded"}   # not the laser operator, not me
    client.post(f"/tasks/{tid}/join", headers=a[1])
    r = client.post(f"/tasks/{tid}/share", headers=a[1], json={"user_id": d[0]})
    assert r.status_code == 200 and r.json()["added"] is True
    assert client.post(f"/tasks/{tid}/share", headers=a[1], json={"user_id": d[0]}).json()["added"] is False  # idempotent
    assert client.post(f"/tasks/{tid}/share", headers=a[1], json={"user_id": lz[0]}).status_code == 422        # wrong department
    assert {p["user_id"]: p["joined_via"] for p in r.json()["participants"]}[d[0]] == "shared"
    assert "Ded" not in {c["name"] for c in client.get(f"/tasks/{tid}/colleagues", headers=a[1]).json()}               # already on it
    assert tid in [t["task_id"] for t in client.get("/tasks/mine", headers=d[1]).json()]
    assert any(n["kind"] == "task_shared" for n in client.get("/notifications", headers=d[1]).json()) \
        if isinstance(client.get("/notifications", headers=d[1]).json(), list) else True


def test_department_view_lists_all_open_tasks_of_my_processes(client, H):
    F = setup_factory(client, H, n_components=3, qty=5, sheets=10)
    P, lz = team(client, H)
    client.post(f"/tasks/{steps_of(client, H, F['comps'][0]['id'])['Designing']['id']}/claim", headers=P["dea"][1])
    rows = client.get("/tasks/department", headers=P["deb"][1]).json()
    assert len([r for r in rows if r["stage"] == "Designing"]) == 3 and {r["stage"] for r in rows} == {"Designing"}
    assert sorted(r["participants"] for r in rows) == [0, 0, 1] and not any(r["i_joined"] for r in rows)


# ------------------------------------------------------------------------------ XP follows the people who actually worked
def xp_total(uid):
    from app.models import XpTransaction
    from sqlalchemy import func
    with SessionLocal() as s:
        return int(s.scalar(select(func.coalesce(func.sum(XpTransaction.amount), 0)).where(XpTransaction.user_id == uid)) or 0)


def test_xp_three_people_three_days_one_task(client, H, F):
    """Mon A logs 3, Tue B logs 3 (A absent), Wed C logs the last 4 and the task completes. A, B and C are all paid, in proportion
    to what they did, exactly once; D joined but never worked and gets nothing."""
    from app.models import OrderXpAward
    from tests.test_v31_order_flow import mk_order, mk_user
    from app.services import order_xp
    o, s, comps = mk_order(client, H, F, qtys=(10,), bending=(False,))
    N = F["procs"]["Nesting"]
    jt = client.post("/job-titles", headers=H["admin"], json={"name": "Nesting 2", "process_ids": [N]}).json()
    cid, ch = mk_user(client, H, "nester_c", jt["id"]); did, dh = mk_user(client, H, "nester_d", jt["id"])
    (aid, ah), (bid, bh) = F["w"]["nester_a"], F["w"]["nester_b"]
    tid = steps(client, H, comps[0]["id"])["Nesting"]["id"]
    assert client.post(f"/tasks/{tid}/progress", headers=ah, json={"completed": 3}).status_code == 200
    assert client.post(f"/tasks/{tid}/join", headers=dh).status_code == 200                      # joins, never works
    assert client.post(f"/tasks/{tid}/progress", headers=bh, json={"completed": 3}).status_code == 200
    assert client.get(f"/orders/{o['id']}/xp", headers=H["admin"]).json() == []                  # not paid before the stage is done
    r = client.post(f"/tasks/{tid}/progress", headers=ch, json={"completed": 4})
    assert r.status_code == 200 and r.json()["task"]["status"] == "completed"
    rows = {x["user_id"]: x for x in client.get(f"/orders/{o['id']}/xp", headers=H["admin"]).json()}
    assert set(rows) == {aid, bid, cid}                                                          # D (joined, no work) is not paid
    assert (rows[aid]["pieces"], rows[bid]["pieces"], rows[cid]["pieces"]) == (3, 3, 4)
    pool = rows[aid]["details"]["pool"]
    assert sum(x["xp"] for x in rows.values()) == pool > 0                                       # the pool is split, never multiplied
    assert abs(rows[aid]["xp"] - rows[bid]["xp"]) <= 1 and rows[cid]["xp"] >= rows[aid]["xp"]   # 3 : 3 : 4 pieces (rounding differs by at most 1 XP)
    assert xp_total(aid) == rows[aid]["xp"] > 0 and xp_total(bid) == rows[bid]["xp"] > 0 and xp_total(did) == 0   # A was absent at the end and is still paid
    # paying again (another update, a retry, a second 'complete') never pays twice
    client.post(f"/tasks/{tid}/complete", headers=ch)
    with SessionLocal() as db:
        from app.models import Order, Process
        res = order_xp.award_stage(db, db.get(Order, o["id"]), db.get(Process, N), 1, None)
        db.commit()
    assert res["awarded"] is False
    assert xp_total(aid) == rows[aid]["xp"] and xp_total(cid) == rows[cid]["xp"]


def test_xp_worker_whose_pieces_were_all_rejected_still_gets_a_share(client, H, F):
    from tests.test_v31_order_flow import mk_order
    o, s, comps = mk_order(client, H, F, qtys=(10,), bending=(False,))
    (aid, ah), (bid, bh) = F["w"]["nester_a"], F["w"]["nester_b"]
    tid = steps(client, H, comps[0]["id"])["Nesting"]["id"]
    assert client.post(f"/tasks/{tid}/progress", headers=bh, json={"rejected": 2}).status_code == 200    # B worked but it was all scrap
    assert client.post(f"/tasks/{tid}/progress", headers=ah, json={"completed": 10}).status_code == 200
    rows = {x["user_id"]: x for x in client.get(f"/orders/{o['id']}/xp", headers=H["admin"]).json()}
    assert set(rows) == {aid, bid} and rows[bid]["pieces"] == 0
    assert rows[aid]["xp"] + rows[bid]["xp"] == rows[aid]["details"]["pool"] and rows[aid]["xp"] > rows[bid]["xp"] >= 0
    assert xp_total(bid) == rows[bid]["xp"]


# ------------------------------------------------------------------------------ daily cap: earned XP is carried over, never lost
def _set_cap(client, H, cap, mode="carry_over"):
    r = client.put("/xp/order-config", headers=H["owner"], json={"daily_cap": cap, "cap_mode": mode})
    assert r.status_code == 200, r.text


def test_xp_over_the_daily_cap_is_carried_over_not_lost(client, H, F):
    from datetime import datetime, timedelta, timezone
    from app.models import XpDeferred
    from tests.test_v31_order_flow import mk_order
    _set_cap(client, H, 1)                                           # absurdly low cap so any award exceeds it
    o, s, comps = mk_order(client, H, F, qtys=(10,), bending=(False,))
    (aid, ah) = F["w"]["nester_a"]
    tid = steps(client, H, comps[0]["id"])["Nesting"]["id"]
    assert client.post(f"/tasks/{tid}/progress", headers=ah, json={"completed": 10}).status_code == 200
    row = client.get(f"/orders/{o['id']}/xp", headers=H["admin"]).json()[0]
    pool = row["details"]["pool"]
    assert row["xp"] == 1 and row["details"]["earned"] == pool and row["details"]["deferred"] == pool - 1 > 0
    assert xp_total(aid) == 1                                        # today only the cap is paid ...
    pend = client.get("/xp/pending", headers=ah).json()
    assert pend["carried_over_total"] == pool - 1                    # ... but the rest is visible and owed
    # tomorrow the cap frees up: the carry-over is released (opening "my XP" is enough) and the worker ends with the full pool
    _set_cap(client, H, 1000)
    with SessionLocal() as db:
        d = db.scalars(select(XpDeferred).where(XpDeferred.user_id == aid)).one()
        d.created_at = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()
    assert client.get("/xp/me", headers=ah).status_code == 200
    assert xp_total(aid) == pool
    client.get("/xp/me", headers=ah); client.get("/xp/me", headers=ah)
    assert xp_total(aid) == pool                                     # idempotent: never pays the carry-over twice
    assert client.get("/xp/pending", headers=ah).json()["carried_over_total"] == 0


def test_cap_trim_mode_keeps_the_old_behaviour_and_pending_estimate(client, H, F):
    from tests.test_v31_order_flow import mk_order
    _set_cap(client, H, 1, "trim")
    o, s, comps = mk_order(client, H, F, qtys=(10,), bending=(False,))
    (aid, ah), (bid, bh) = F["w"]["nester_a"], F["w"]["nester_b"]
    tid = steps(client, H, comps[0]["id"])["Nesting"]["id"]
    client.post(f"/tasks/{tid}/progress", headers=ah, json={"completed": 4})
    est = client.get("/xp/pending", headers=ah).json()["open_stages"]       # stage not finished: an estimate, nothing paid yet
    assert est and est[0]["my_pieces"] == 4 and est[0]["estimated_xp"] > 0 and xp_total(aid) == 0
    client.post(f"/tasks/{tid}/progress", headers=bh, json={"completed": 6})
    assert client.get("/xp/pending", headers=ah).json()["carried_over_total"] == 0   # trim mode: nothing carried
    assert client.put("/xp/order-config", headers=H["owner"], json={"cap_mode": "bogus"}).status_code == 422
    _set_cap(client, H, 120)                                                         # restore the default for later tests


# ------------------------------------------------------------------------------ a cancelled order still pays for the work already done
def test_cancelled_order_pays_for_the_completed_share_exactly_once(client, H, F):
    from tests.test_v31_order_flow import mk_order
    o, s, comps = mk_order(client, H, F, qtys=(10,), bending=(False,))
    (aid, ah), (bid, bh) = F["w"]["nester_a"], F["w"]["nester_b"]
    tid = steps(client, H, comps[0]["id"])["Nesting"]["id"]
    assert client.post(f"/tasks/{tid}/progress", headers=ah, json={"completed": 4}).status_code == 200
    assert client.post(f"/tasks/{tid}/progress", headers=bh, json={"completed": 2}).status_code == 200        # 6 of 10 done, stage not finished
    assert client.get(f"/orders/{o['id']}/xp", headers=H["admin"]).json() == [] and xp_total(aid) == 0 == xp_total(bid)
    assert client.patch(f"/orders/{o['id']}", headers=H["employee"], json={"status": "cancelled"}).status_code == 403
    assert client.patch(f"/orders/{o['id']}", headers=H["admin"], json={"status": "cancelled"}).status_code == 200
    rows = {x["user_id"]: x for x in client.get(f"/orders/{o['id']}/xp", headers=H["admin"]).json()}
    assert set(rows) == {aid, bid} and (rows[aid]["pieces"], rows[bid]["pieces"]) == (4, 2)
    pool = rows[aid]["details"]["pool"]
    assert rows[aid]["details"]["cancelled_order_fraction"] == 0.6
    assert rows[aid]["xp"] + rows[bid]["xp"] == pool > 0 and rows[aid]["xp"] > rows[bid]["xp"]                # split 4 : 2, total = the scaled pool
    assert xp_total(aid) == rows[aid]["xp"] and xp_total(bid) == rows[bid]["xp"]
    # cancelling again / re-saving never pays twice
    client.patch(f"/orders/{o['id']}", headers=H["admin"], json={"status": "cancelled"})
    assert xp_total(aid) == rows[aid]["xp"] and xp_total(bid) == rows[bid]["xp"]
    from app.models import AuditLog
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog.id).where(AuditLog.action == "order.cancel_xp", AuditLog.entity_id == str(o["id"]))) is not None


def test_cancelling_an_order_with_no_work_pays_nothing(client, H, F):
    from tests.test_v31_order_flow import mk_order
    o, s, comps = mk_order(client, H, F, qtys=(10,), bending=(False,))
    assert client.patch(f"/orders/{o['id']}", headers=H["admin"], json={"status": "cancelled"}).status_code == 200
    assert client.get(f"/orders/{o['id']}/xp", headers=H["admin"]).json() == []
