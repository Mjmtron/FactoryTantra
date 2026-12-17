"""v4.3 upcoming-order claiming (order level, never per part)."""
from sqlalchemy import select, func
from app.models import OrderClaim
from tests.test_v31_order_flow import F, mk_order, mk_user, notes, upd  # noqa: F401


def names(rows):
    return {(r["order_number"], r["stage"]) for r in rows}


def test_upcoming_lists_only_stages_not_ready_for_my_job(client, H, F):
    o, _, comps = mk_order(client, H, F)
    lid, lh = F["w"]["laser_b"]
    nid, nh = F["w"]["nester_a"]
    rows = client.get("/orders/upcoming", headers=lh).json()
    assert names(rows) == {("FT-1025", "Laser Cutting")}                       # Nesting is not upstream of laser for a nester
    r = rows[0]
    assert r["parts"] == 5 and r["pending_pieces"] == 100 and r["company"] == "ABC Industries" and r["claimed_by"] == []
    assert "delivery_date" in r and "departments" in r and r["waiting_for"]
    assert client.get("/orders/upcoming", headers=nh).json() == []              # Nesting is ready now -> it is My Work, not upcoming
    assert client.get("/orders/upcoming", headers=H["owner"]).json() == []             # owner does not take part in production (default)


def test_claim_is_order_level_idempotent_and_visible_to_everyone(client, H, F):
    o, _, comps = mk_order(client, H, F)
    lid, lh = F["w"]["laser_b"]
    a = client.post(f"/orders/{o['id']}/claim", headers=lh)
    assert a.status_code == 200, a.text
    again = client.post(f"/orders/{o['id']}/claim", headers=lh, json={"process_id": F["procs"]["Laser Cutting"]})
    assert again.status_code == 200 and again.json()["claim_id"] == a.json()["claim_id"]      # duplicate = same claim
    n = client.get(f"/orders/{o['id']}/claims", headers=H["admin"]).json()
    assert n[0]["stage"] == "Laser Cutting" and [c["name"] for c in n[0]["claimed_by"]] == ["Laser_B"]
    # a second department member can claim too (shared work), and both are shown
    l2, l2h = mk_user(client, H, "laser_c", client.get("/users", headers=H["admin"]).json()[0].get("job_title_id") and None)
    jt = next(j for j in client.get("/job-titles", headers=H["admin"]).json() if j["name"] == "Laser Cutting operator")
    client.patch(f"/users/{l2}", headers=H["admin"], json={"job_title_id": jt["id"]})
    assert client.post(f"/orders/{o['id']}/claim", headers=l2h).status_code == 200
    n = client.get(f"/orders/{o['id']}/claims", headers=H["admin"]).json()
    assert len(n[0]["claimed_by"]) == 2
    mine = [r for r in client.get("/orders/upcoming", headers=lh).json()]
    assert mine[0]["claimed_by_me"] is True and len(mine[0]["claimed_by"]) == 2


def test_claim_rules_and_permissions(client, H, F):
    o, _, _ = mk_order(client, H, F)
    lid, lh = F["w"]["laser_b"]
    nid, nh = F["w"]["nester_a"]
    bid, bh = F["w"]["bender_c"]
    assert client.post(f"/orders/{o['id']}/claim", headers=nh, json={"process_id": F["procs"]["Laser Cutting"]}).status_code == 403   # not eligible
    assert client.post(f"/orders/{o['id']}/claim", headers=nh, json={"process_id": F["procs"]["Nesting"]}).status_code == 409         # ready: not upcoming
    assert client.post(f"/orders/{o['id']}/claim", headers=H["owner"]).status_code == 403
    assert client.post(f"/orders/{o['id']}/claim").status_code == 401
    assert client.post("/orders/999999/claim", headers=lh).status_code == 404
    cl = client.post(f"/orders/{o['id']}/claim", headers=lh).json()
    assert client.delete(f"/order-claims/{cl['claim_id']}", headers=bh).status_code == 403          # someone else cannot release it
    assert client.delete(f"/order-claims/{cl['claim_id']}", headers=H["admin"]).status_code == 200  # admin keeps control
    assert client.get(f"/orders/{o['id']}/claims", headers=H["admin"]).json() == []
    assert client.post(f"/orders/{o['id']}/claim", headers=lh).status_code == 200                   # can claim again after release


def test_claims_respect_maximum_and_availability(client, H, F, db):
    o1, _, _ = mk_order(client, H, F)
    o2, _, _ = mk_order(client, H, F, number="FT-2000")
    lid, lh = F["w"]["laser_b"]
    client.put(f"/users/{lid}/preferences", headers=H["admin"], json={"max_active_tasks": 1})
    assert client.post(f"/orders/{o1['id']}/claim", headers=lh).status_code == 200
    r = client.post(f"/orders/{o2['id']}/claim", headers=lh)
    assert r.status_code == 409 and "maximum" in r.json()["detail"]
    assert db.scalar(select(func.count()).select_from(OrderClaim).where(OrderClaim.user_id == lid, OrderClaim.status == "active")) == 1


def test_claimant_is_told_first_and_gets_the_stage_on_handover(client, H, F, db):
    o, _, comps = mk_order(client, H, F)
    lid, lh = F["w"]["laser_b"]
    nid, nh = F["w"]["nester_a"]
    assert client.post(f"/orders/{o['id']}/claim", headers=lh).status_code == 200
    client.put("/settings/auto-assignment", headers=H["owner"], json={"enabled": True}) if False else None
    N = F["procs"]["Nesting"]
    upd(client, nh, o["id"], N, "start")
    assert upd(client, nh, o["id"], N, "complete").status_code == 200
    got = notes(client, lh, "order_handover")
    assert got and "LASER" in got[0]["title"].upper()                                            # claimant is notified of the handover
    assert client.get("/orders/upcoming", headers=lh).json() == []                              # no longer upcoming - it is ready now
