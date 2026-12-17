"""v2.3 step 2: skill progression, assessments, training, skill-gated assignment, shared-task XP, recommendations."""
import pytest
from tests.test_integration import mk_worker, setup_factory, steps_of
from tests.test_production import F, W, assign, prog, ready_designing, step  # noqa: F401
from tests.test_staff import employee, procs, title
from app.services import skills as sk
import pytest as _pytest_legacy
pytestmark = _pytest_legacy.mark.usefixtures("legacy_xp")   # these tests verify the per-piece XP modes


def pid(client, H, name="Designing"):
    return procs(client, H)[name]["id"]


def rating(client, hdr, process_id):
    rows = client.get("/skills/me", headers=hdr).json()["skills"]
    return next((r for r in rows if r["process_id"] == process_id), None)


def test_level_names_and_split_helper():
    assert [sk.level_for_rating(x) for x in (0, 25, 45, 65, 85, 100)] == \
        ["Beginner", "Developing", "Intermediate", "Advanced", "Expert", "Expert"]
    for total in (1, 7, 10, 99):
        parts = sk.split_amount(total, [(1, 33), (2, 33), (3, 34)])
        assert sum(parts.values()) == total


def test_production_builds_rating_but_is_capped_without_assessment(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    for _ in range(3):
        assert prog(client, ah, sid, completed=3).status_code == 200
    r = rating(client, ah, pid(client, H))
    assert r and 0 < r["rating"] <= sk.AUTO_CAP and r["samples"] == 3 and r["verified"] is False
    assert r["enough_data"] is False                                   # 3 < MIN_SAMPLES -> honest "not enough data"


def test_rework_and_rejects_do_not_raise_rating_like_clean_work(client, H):
    F = setup_factory(client, H, n_components=2, qty=10, sheets=30)
    a = mk_worker(client, H, "clean")
    b = mk_worker(client, H, "messy")
    sa = steps_of(client, H, F["comps"][0]["id"])["Designing"]["id"]
    sb = steps_of(client, H, F["comps"][1]["id"])["Designing"]["id"]
    assign(client, H, sa, a[0]); assign(client, H, sb, b[0])
    assert prog(client, a[1], sa, completed=10).status_code == 200
    assert prog(client, b[1], sb, completed=5, rejected=5, rejection_mode="remake").status_code == 200
    P = pid(client, H)
    assert rating(client, a[1], P)["rating"] > rating(client, b[1], P)["rating"]


def test_assessment_sets_rating_is_audited_and_only_by_assessors(client, H, F, W):
    uid, ah = W["alice"]
    P = pid(client, H)
    body = {"user_id": uid, "process_id": P, "score": 90, "kind": "practical", "note": "Cut test passed"}
    assert client.post("/skills/assessments", headers=ah, json=body).status_code == 403          # employees cannot
    r = client.post("/skills/assessments", headers=H["admin"], json=body)
    assert r.status_code == 201 and r.json()["verified"] is True and r.json()["rating"] >= 70
    assert r.json()["level"] in ("Advanced", "Expert")
    hist = client.get(f"/skills/assessments/{uid}", headers=ah).json()
    assert hist[0]["score"] == 90 and hist[0]["rating_before"] == 0
    assert client.post("/skills/assessments", headers=H["admin"], json={**body, "kind": "vibes"}).status_code == 422
    assert client.post("/skills/assessments", headers=H["admin"], json={**body, "score": 101}).status_code == 422
    other = mk_worker(client, H, "carol")
    assert client.get(f"/skills/users/{uid}", headers=other[1]).status_code == 403     # privacy between colleagues
    # assessed people may exceed the production cap
    sid, _ = ready_designing(client, H, F, W)
    assert rating(client, ah, P)["rating"] > sk.AUTO_CAP - 1


def test_nobody_assesses_themselves(client, H):
    P = pid(client, H)
    me = client.get("/auth/me", headers=H["admin"]).json()["id"]
    assert client.post("/skills/assessments", headers=H["admin"],
                       json={"user_id": me, "process_id": P, "score": 100, "kind": "supervisor"}).status_code == 403


def test_training_record_history_and_capped_bump(client, H, F, W):
    uid, ah = W["alice"]
    P = pid(client, H)
    t = client.post("/training", headers=H["admin"], json={"user_id": uid, "title": "Nesting basics", "process_id": P})
    assert t.status_code == 201 and t.json()["status"] == "planned" and rating(client, ah, P) is None
    assert client.post(f"/training/{t.json()['id']}/complete", headers=H["admin"]).json()["status"] == "completed"
    assert client.post(f"/training/{t.json()['id']}/complete", headers=H["admin"]).status_code == 409
    assert rating(client, ah, P)["rating"] == sk.TRAINING_BUMP
    assert client.get(f"/training/users/{uid}", headers=ah).json()[0]["title"] == "Nesting basics"
    assert client.post("/training", headers=ah, json={"user_id": uid, "title": "self"}).status_code == 403
    bad = client.post("/training", headers=H["admin"], json={"user_id": uid, "title": "x1", "trainer_id": uid})
    assert bad.status_code == 422


# ------------------------------------------------------------------ skill-gated assignment
def test_restricted_process_blocks_manual_assign_until_override_recorded(client, H, F, W):
    P = pid(client, H)
    assert client.put(f"/skills/requirements/{P}", headers=H["employee"], json={"min_rating": 60, "restricted": True}).status_code == 403
    assert client.put(f"/skills/requirements/{P}", headers=H["admin"], json={"min_rating": 60, "restricted": True}).status_code == 200
    uid, ah = W["alice"]
    s = step(client, H, F, 0, "Designing")["id"]
    r = client.post(f"/tasks/{s}/assign", headers=H["admin"], json={"assignee_id": uid})
    assert r.status_code == 409 and "override_reason" in r.json()["detail"]
    assert step(client, H, F, 0, "Designing")["assigned_user_id"] is None
    ok = client.post(f"/tasks/{s}/assign", headers=H["admin"], json={"assignee_id": uid, "override_reason": "Supervised by Ravi today"})
    assert ok.status_code == 200 and ok.json()["skill_check"]["override_recorded"] is True
    ov = client.get("/skills/overrides", headers=H["admin"]).json()
    assert ov[0]["reason"] == "Supervised by Ravi today" and ov[0]["restricted"] is True
    # a qualified person needs no override
    client.post("/skills/assessments", headers=H["admin"],
                json={"user_id": W["bob"][0], "process_id": P, "score": 95, "kind": "supervisor"})
    s2 = step(client, H, F, 1, "Designing")["id"]
    assert client.post(f"/tasks/{s2}/assign", headers=H["admin"], json={"assignee_id": W["bob"][0]}).status_code == 200


def test_soft_requirement_warns_but_allows(client, H, F, W):
    P = pid(client, H)
    client.put(f"/skills/requirements/{P}", headers=H["admin"], json={"min_rating": 50, "restricted": False})
    s = step(client, H, F, 0, "Designing")["id"]
    r = client.post(f"/tasks/{s}/assign", headers=H["admin"], json={"assignee_id": W["alice"][0]})
    assert r.status_code == 200 and "warning" in r.json()["skill_check"]


def test_no_requirement_means_v22_behaviour(client, H, F, W):
    s = step(client, H, F, 0, "Designing")["id"]
    r = client.post(f"/tasks/{s}/assign", headers=H["admin"], json={"assignee_id": W["alice"][0]})
    assert r.status_code == 200 and "skill_check" not in r.json()


def test_auto_assign_never_gives_restricted_work_to_unqualified_and_prefers_skilled(client, H):
    F = setup_factory(client, H, n_components=2, qty=5, sheets=20)
    t = title(client, H, "Designer", ["Designing"])
    novice, _ = employee(client, H, "novice", t)
    expert, _ = employee(client, H, "expert", t)
    P = pid(client, H)
    client.put(f"/skills/requirements/{P}", headers=H["admin"], json={"min_rating": 60, "restricted": True})
    res = client.post("/tasks/auto-assign", headers=H["admin"], json={"process_id": P}).json()
    assert res["assigned"] == [] and "skill" in res["unassignable"][0]["reason"]
    client.post("/skills/assessments", headers=H["admin"], json={"user_id": expert, "process_id": P, "score": 90, "kind": "practical"})
    res = client.post("/tasks/auto-assign", headers=H["admin"], json={"process_id": P}).json()
    assert {a["assignee_id"] for a in res["assigned"]} == {expert}


def test_claim_of_restricted_task_needs_skill(client, H):
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    t = title(client, H, "Designer", ["Designing"])
    uid, uh = employee(client, H, "claimer", t)
    P = pid(client, H)
    sid = steps_of(client, H, F["comps"][0]["id"])["Designing"]["id"]
    client.put(f"/skills/requirements/{P}", headers=H["admin"], json={"min_rating": 60, "restricted": True})
    assert client.post(f"/tasks/{sid}/claim", headers=uh).status_code == 403
    client.post("/skills/assessments", headers=H["admin"], json={"user_id": uid, "process_id": P, "score": 90, "kind": "practical"})
    assert client.post(f"/tasks/{sid}/claim", headers=uh).status_code == 200


# ------------------------------------------------------------------ shared task XP
def test_shared_task_xp_is_split_by_manager_plan_and_total_is_unchanged(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    a, b = W["alice"][0], W["bob"][0]
    bad = client.put(f"/tasks/{sid}/contributions", headers=H["admin"],
                     json={"contributions": [{"user_id": a, "share_pct": 70}, {"user_id": b, "share_pct": 20}]})
    assert bad.status_code == 422
    assert client.put(f"/tasks/{sid}/contributions", headers=ah, json={"contributions": []}).status_code == 403
    ok = client.put(f"/tasks/{sid}/contributions", headers=H["admin"], json={"contributions": [
        {"user_id": a, "share_pct": 60, "role": "Cutting"}, {"user_id": b, "share_pct": 40, "role": "Setup"}]})
    assert ok.status_code == 200
    out = prog(client, ah, sid, completed=10).json()
    xa = client.get("/xp/me", headers=ah).json()["balances"]
    xb = client.get("/xp/me", headers=W["bob"][1]).json()["balances"]
    log_award_a = xa["earned"]; log_award_b = xb["earned"]
    assert log_award_a + log_award_b == out["xp_awarded"]               # nothing created or lost
    assert log_award_b > 0 and log_award_a > log_award_b                # bob (40%) is paid although alice typed it
    # replaced plan supersedes, never duplicates
    client.put(f"/tasks/{sid}/contributions", headers=H["admin"], json={"contributions": [{"user_id": b, "share_pct": 100}]})
    assert [c["user_id"] for c in client.get(f"/tasks/{sid}/contributions", headers=ah).json()["contributions"]] == [b]


def test_shared_entry_correction_changes_quantities_but_not_xp_automatically(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    a, b = W["alice"][0], W["bob"][0]
    client.put(f"/tasks/{sid}/contributions", headers=H["admin"],
               json={"contributions": [{"user_id": a, "share_pct": 50}, {"user_id": b, "share_pct": 50}]})
    out = prog(client, ah, sid, completed=8).json()
    before = (client.get("/xp/me", headers=ah).json()["balances"], client.get("/xp/me", headers=W["bob"][1]).json()["balances"])
    c = client.post("/corrections", headers=H["admin"], json={"production_log_id": out["log_id"], "corrected_completed": 4,
                    "corrected_rejected": 0, "reason": "Counted again", "error_class": "incorrect_quantity"}).json()
    assert c["status"] == "approved" and c["xp_delta"] == 0 and "adjust" in c["decision_note"]
    assert step(client, H, F, 0, "Designing")["completed_qty"] == 4
    after = (client.get("/xp/me", headers=ah).json()["balances"], client.get("/xp/me", headers=W["bob"][1]).json()["balances"])
    assert before == after


def test_pending_shared_xp_is_released_for_every_contributor(client, H, F, W):
    client.put("/xp/config", headers=H["owner"], json={"mode": "adaptive", "require_verification": True})
    sid, ah = ready_designing(client, H, F, W)
    a, b = W["alice"][0], W["bob"][0]
    client.put(f"/tasks/{sid}/contributions", headers=H["admin"],
               json={"contributions": [{"user_id": a, "share_pct": 50}, {"user_id": b, "share_pct": 50}]})
    out = prog(client, ah, sid, completed=6).json()
    pa = client.get("/xp/me", headers=ah).json()["balances"]["pending"]
    pb = client.get("/xp/me", headers=W["bob"][1]).json()["balances"]["pending"]
    assert pa + pb == out["xp_awarded"] > 0
    assert client.post(f"/xp/verify/{out['log_id']}", headers=H["admin"]).json()["released"] == out["xp_awarded"]
    assert client.get("/xp/me", headers=W["bob"][1]).json()["balances"]["pending"] == 0


# ------------------------------------------------------------------ recommendations
def test_recommendations_are_labelled_generated_and_flag_missing_data(client, H, F, W):
    sid, ah = ready_designing(client, H, F, W)
    prog(client, ah, sid, completed=2)
    rec = client.get("/skills/recommendations", headers=H["admin"]).json()
    assert rec["generated"] is True
    kinds = {i["kind"] for i in rec["items"]}
    assert "insufficient_data" in kinds
    assert client.get("/skills/recommendations", headers=ah).status_code == 403


def test_recommendation_needs_training_and_ready_for_advanced(client, H):
    from app.core.db import SessionLocal
    from app.models import SkillProfile
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    weak, _ = employee(client, H, "weakone")
    strong, _ = employee(client, H, "strongone")
    P = pid(client, H)
    with SessionLocal() as db:
        db.add(SkillProfile(user_id=weak, process_id=P, rating=15, quality_ema=0.4, samples=12))
        db.commit()
    client.post("/skills/assessments", headers=H["admin"], json={"user_id": strong, "process_id": P, "score": 95, "kind": "practical"})
    items = client.get("/skills/recommendations", headers=H["admin"]).json()["items"]
    got = {(i["user_id"], i["kind"]) for i in items}
    assert (weak, "needs_training") in got and (strong, "ready_for_advanced") in got
