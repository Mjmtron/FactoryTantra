"""v2.3 step 3: productivity vs standard (downtime excluded), consistency, evaluation, achievements, leaderboards, dashboard."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from app.core.db import SessionLocal
from app.models import ComponentProcess, Machine, MachineDowntime, ProductionLog
from app.services import performance as perf
from tests.test_integration import mk_worker, setup_factory, steps_of
from tests.test_production import F, W, assign, prog, ready_designing, step  # noqa: F401
from tests.test_staff import procs


def _backdated_log(step_id, user_id, minutes_ago, good=0):
    with SessionLocal() as db:
        db.add(ProductionLog(component_process_id=step_id, user_id=user_id, completed_delta=good,
                             created_at=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago), note="seed"))
        db.commit()


def test_productivity_uses_standard_time_and_excludes_machine_downtime(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    uid = W["alice"][0]
    _backdated_log(sid, uid, 30)
    with SessionLocal() as db:
        st = db.get(ComponentProcess, sid)
        std = float(st.process.std_minutes_per_piece)
        p = perf.productivity(db, st, uid, 6)
        assert p is not None and abs(p - min(6 * std / 30, 1.2)) < 0.05          # ~30 min elapsed
        m = Machine(name="LaserX", category="laser")
        db.add(m); db.flush()
        st.machine_id = m.id
        now = datetime.now(timezone.utc)
        db.add(MachineDowntime(machine_id=m.id, started_at=now - timedelta(minutes=25), ended_at=now - timedelta(minutes=5), reason="fault"))
        db.commit()
        p2 = perf.productivity(db, st, uid, 6)
        assert p2 > p * 2.5                    # 20 of the 30 minutes were the machine's fault, not the employee's
        assert perf.productivity(db, st, uid, 0) is None


def test_productivity_unmeasurable_is_none_not_a_penalty(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    with SessionLocal() as db:
        st = db.get(ComponentProcess, sid)
        assert perf.productivity(db, st, W["alice"][0], 5) is None             # no baseline yet


def test_adaptive_xp_records_measured_productivity_factor(client, H, F, W):
    client.put("/xp/config", headers=H["owner"], json={"mode": "adaptive"})
    sid, ah = ready_designing(client, H, F, W)
    _backdated_log(sid, W["alice"][0], 20)
    out = prog(client, ah, sid, completed=4)
    assert out.status_code == 200
    hist = client.get("/xp/me", headers=ah).json()["history"]
    award = next(h for h in hist if h["kind"] == "award")
    assert award["details"]["mode"] == "adaptive" and award["details"]["factors"]["productivity"] != 0.7   # measured, not neutral


def test_consistency_needs_history(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    uid = W["alice"][0]
    with SessionLocal() as db:
        assert perf.consistency(db, uid) is None
    for _ in range(5):
        prog(client, ah, sid, completed=1)
    with SessionLocal() as db:
        assert perf.consistency(db, uid) is not None and perf.consistency(db, uid) >= 0.9


# ------------------------------------------------------------------ evaluation
def test_performance_access_rules_and_content(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    uid = W["alice"][0]
    prog(client, ah, sid, completed=8, rejected=2)
    me = client.get("/performance/me", headers=ah).json()
    assert me["quality"]["good"] == 8 and me["quality"]["rejected"] == 2 and me["quality"]["rate"] == 0.8
    assert me["attendance"] == {"recorded": False} and any("not a performance rating" in n for n in me["notes"])
    assert client.get(f"/performance/users/{uid}", headers=W["bob"][1]).status_code == 403     # colleagues cannot peek
    assert client.get(f"/performance/users/{uid}", headers=H["admin"]).status_code == 200
    assert client.get("/performance/me", headers=H["owner"]).status_code == 404


def test_correction_changes_the_original_employees_quality_and_external_cause_is_labelled(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    uid = W["alice"][0]
    out = prog(client, ah, sid, completed=10).json()
    client.post("/corrections", headers=H["admin"], json={"production_log_id": out["log_id"], "corrected_completed": 6,
                "corrected_rejected": 4, "reason": "Defective sheet found", "error_class": "material_defect"})
    me = client.get("/performance/me", headers=ah).json()
    assert me["quality"]["good"] == 6 and me["quality"]["rejected"] == 4           # attributed to alice, not to the admin
    assert me["corrections"]["external_cause"] == 1 and me["corrections"]["count"] == 1
    admin_id = client.get("/auth/me", headers=H["admin"]).json()["id"]
    admin = client.get(f"/performance/users/{admin_id}", headers=H["admin"]).json()
    assert admin["quality"]["good"] == 0                                         # the reversal log is not the admin's output


def test_quality_by_process_has_team_context(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    prog(client, ah, sid, completed=5)
    bp = client.get("/performance/me", headers=ah).json()["by_process"][0]
    assert bp["process"] == "Designing" and bp["quality"] == 1.0 and bp["team_quality"] == 1.0


# ------------------------------------------------------------------ achievements + leaderboards
def _alice_30_clean_pieces(client, H, F, W):
    uid, ah = W["alice"]
    for i in range(3):
        sid = step(client, H, F, i, "Designing")["id"]
        assign(client, H, sid, uid)
        assert prog(client, ah, sid, completed=10).status_code == 200
    return uid, ah


def test_evaluate_awards_quality_champion_once_with_bonus_xp(client, H, F, W):
    uid, ah = _alice_30_clean_pieces(client, H, F, W)
    before = client.get("/xp/me", headers=ah).json()["balances"]["bonus"]
    got = client.post("/achievements/evaluate", headers=H["admin"]).json()["awarded"]
    assert {"user_id": uid, "code": "quality_champion"} in got
    mine = {a["code"]: a for a in client.get("/achievements/me", headers=ah).json()}
    assert mine["quality_champion"]["earned"] is True
    assert client.get("/xp/me", headers=ah).json()["balances"]["bonus"] == before + mine["quality_champion"]["xp_reward"]
    assert client.post("/achievements/evaluate", headers=H["admin"]).json()["awarded"] == []     # idempotent
    assert client.post("/achievements/evaluate", headers=ah).status_code == 403


def test_manual_achievement_rules(client, H, F, W):
    uid, ah = W["alice"]
    b = {"user_id": uid, "code": "problem_solver", "reason": "Fixed the nesting jam"}
    assert client.post("/achievements/award", headers=ah, json=b).status_code == 403
    assert client.post("/achievements/award", headers=H["admin"], json={**b, "code": "quality_champion"}).status_code == 422
    assert client.post("/achievements/award", headers=H["admin"], json={**b, "reason": "ok"}).status_code == 422
    assert client.post("/achievements/award", headers=H["admin"], json=b).json()["awarded"] is True
    assert client.post("/achievements/award", headers=H["admin"], json=b).json()["awarded"] is False


def test_leaderboards_are_separate_positive_only_and_visible_to_employees(client, H, F, W):
    uid, ah = _alice_30_clean_pieces(client, H, F, W)
    lb = client.get("/leaderboards", headers=W["bob"][1]).json()
    assert set(lb["boards"]) == {"quality", "productivity", "team", "improvement", "mentoring"}
    assert [e["user_id"] for e in lb["boards"]["quality"]] == [uid]
    assert lb["boards"]["productivity"] == []              # not enough measurable updates -> nobody is ranked
    # a person under the minimum is simply absent, never shown as "last"
    assert W["bob"][0] not in [e["user_id"] for e in lb["boards"]["quality"]]


# ------------------------------------------------------------------ intelligence dashboard
def test_dashboard_separates_facts_from_recommendations_and_is_permissioned(client, H, F, W):
    uid, ah = W["alice"]
    for i in range(3):
        sid = step(client, H, F, i, "Designing")["id"]
        assign(client, H, sid, uid)
        prog(client, ah, sid, completed=7, rejected=3)
    pid = procs(client, H)["Designing"]["id"]
    client.put(f"/skills/requirements/{pid}", headers=H["admin"], json={"min_rating": 50, "restricted": False})
    with SessionLocal() as db:
        m = Machine(name="Press1", category="press")
        db.add(m); db.flush()
        db.add(MachineDowntime(machine_id=m.id, started_at=datetime.now(timezone.utc) - timedelta(hours=12),
                               ended_at=datetime.now(timezone.utc), reason="hydraulics"))
        db.commit()
    assert client.get("/dashboard/intelligence", headers=ah).status_code == 403
    d = client.get("/dashboard/intelligence", headers=H["admin"]).json()
    assert set(d) == {"measured", "recommendations"}
    m = d["measured"]
    assert m["quality"]["good"] == 21 and m["quality"]["rejected"] == 9 and m["quality"]["rejection_rate"] == 0.3
    assert m["workforce"]["active_employees"] >= 2 and "attendance" in m["not_measured"]
    assert m["productivity"]["machine_downtime_minutes"]["Press1"] >= 700
    r = d["recommendations"]
    assert r["generated"] is True and "not facts" in r["note"]
    kinds = {i["kind"] for i in r["items"]}
    assert {"engineering_review", "machine_downtime", "unqualified_assignment"} <= kinds
    assert all("evidence" in i for i in r["items"])                    # every suggestion shows what it rests on
    assert "xp" in m and isinstance(m["xp"]["achievement_distribution"], dict)
