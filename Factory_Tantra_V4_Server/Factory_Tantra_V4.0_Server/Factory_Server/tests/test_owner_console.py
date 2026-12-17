"""v3.0 owner analytics, finance, CSV export, browser sessions and security monitoring."""
from datetime import date, timedelta
import pytest
from sqlalchemy import select, text
from app.api import owner as owner_api
from app.models import Machine, Process, ProductionLog, User
from app.services import owner_analytics as oa
from tests.test_integration import mk_worker, setup_factory, steps_of
from tests.test_production import F, W, assign, prog, ready_designing, step  # noqa: F401


def spread_logs(db, days=4):
    """Make production logs look like they happened on several different days (a rate needs >= 3 output days)."""
    # production_logs is an append-only ledger (trigger); the test database user may switch the trigger off just for this backdating.
    db.execute(text("alter table production_logs disable trigger user"))
    db.execute(text("update production_logs set created_at = now() - ((id % :d) || ' days')::interval"), {"d": days})
    db.execute(text("alter table production_logs enable trigger user"))
    db.commit()


def fake_rates(db, per_day=1.0):
    return {p.id: {"process": p.name, "pieces": 30, "output_days": 10, "per_day": per_day, "working_days_per_week": 5.0,
                   "per_week": per_day * 5, "sufficient": True} for p in db.scalars(select(Process))}


def test_analytics_need_permission_and_finance_is_owner_only(client, H):
    for path in ("/owner/overview", "/owner/bottlenecks", "/owner/delay-risk", "/owner/capacity", "/owner/quality",
                 "/owner/utilisation", "/owner/inventory", "/owner/delivery"):
        assert client.get(path, headers=H["employee"]).status_code == 403, path
        assert client.get(path, headers=H["admin"]).status_code == 200, path
    for path in ("/owner/finance/profitability", "/owner/finance/revenue-expenses"):
        assert client.get(path, headers=H["admin"]).status_code == 403
        assert client.get(path, headers=H["owner"]).status_code == 200


def test_bottleneck_uses_real_output_days_and_lists_missing_history(client, H, F, W, db):
    d, ah = ready_designing(client, H, F, W)
    for _ in range(4):
        assert prog(client, ah, d, completed=1).status_code == 200
    spread_logs(db)
    b = client.get("/owner/bottlenecks", headers=H["owner"]).json()
    design = next(p for p in b["processes"] if p["process"] == "Designing")
    assert design["history_days"] == 4 and design["pieces_per_day"] == 1.0 and design["pending_pieces"] > 0
    assert design["days_to_clear_backlog"] == pytest.approx(design["pending_pieces"] / 1.0, abs=0.1)
    assert b["bottleneck"]["process"] == "Designing"
    assert "Nesting" in b["missing"]                                  # has pending work but no history -> not guessed
    nest = next(p for p in b["processes"] if p["process"] == "Nesting")
    assert nest["days_to_clear_backlog"] is None and "insufficient" in nest["confidence"]


def test_delay_risk_levels(client, H, F, db, monkeypatch):
    oid = F["order"]["id"]
    today = date.today()
    def set_delivery(d):
        db.execute(text("update orders set expected_delivery=:d where id=:i"), {"d": d, "i": oid})
        db.execute(text("update suborders set delivery_date=null"))
        db.execute(text("update components set delivery_date=null"))
        db.commit()
    def risk():
        return next(o for o in client.get("/owner/delay-risk", headers=H["owner"]).json()["orders"] if o["order_id"] == oid)
    set_delivery(None)
    assert risk()["delay_risk"] == "no_delivery_date"
    set_delivery(today - timedelta(days=2))
    assert risk()["delay_risk"] == "late"
    set_delivery(today + timedelta(days=5))
    assert risk()["delay_risk"] == "insufficient_data"                # no history => no prediction, no invented date
    assert risk()["expected_completion"] is None
    monkeypatch.setattr(oa, "process_rates", lambda db_, days=30: fake_rates(db_, per_day=1.0))      # 1 piece/day everywhere
    r = risk()
    assert r["delay_risk"] == "high" and r["expected_completion"] is not None and "slowest stage" in r["reason"]
    monkeypatch.setattr(oa, "process_rates", lambda db_, days=30: fake_rates(db_, per_day=10000.0))
    set_delivery(today + timedelta(days=30))
    assert risk()["delay_risk"] == "low"
    assert "Treat as an early warning" in client.get("/owner/delay-risk", headers=H["owner"]).json()["method"]


def test_capacity_marks_estimates_and_missing(client, H, F, db, monkeypatch):
    c = client.get("/owner/capacity", headers=H["owner"]).json()
    assert c["estimate"] and c["additional_capacity_pieces"] is None and c["missing_history"]
    monkeypatch.setattr(oa, "process_rates", lambda db_, days=30: fake_rates(db_, per_day=20.0))
    c = client.get("/owner/capacity?horizon_days=14", headers=H["owner"]).json()
    row = next(r for r in c["departments"] if r["process"] == "Laser Cutting")
    assert row["daily_capacity"] == 20.0 and row["weekly_capacity"] == 100.0
    assert row["capacity_in_horizon"] == 200 and row["available_in_horizon"] == 200 - row["committed_pieces"]
    assert c["additional_capacity_pieces"] >= 0 and c["limiting_department"]


def test_quality_by_machine_not_by_person(client, H, F, W, db):
    d, ah = ready_designing(client, H, F, W)
    prog(client, ah, d, completed=2)
    m = Machine(name="Laser A")
    db.add(m); db.flush()
    uid = db.scalar(select(User.id).where(User.username == "alice"))
    for day in (0, 2):
        db.add(ProductionLog(component_process_id=d, user_id=uid, machine_id=m.id, completed_delta=0, rejected_delta=3,
                             created_at=text(f"now() - interval '{day} days'")))
    db.commit()
    q = client.get("/owner/quality", headers=H["owner"]).json()
    assert q["rejections_by_machine"]["Laser A"] == 6
    assert q["defect_categories"]["available"] is False and "not by person" in q["fairness_note"]
    assert "alice" not in str(q).lower() and "user_id" not in str(q)
    assert any(r["days_with_rejects"] == 2 for r in q["recurring_by_drawing"])


def test_utilisation_is_relative_to_standard_minutes(client, H, F, W, db):
    d, ah = ready_designing(client, H, F, W)
    prog(client, ah, d, completed=3)
    u = client.get("/owner/utilisation", headers=H["owner"]).json()
    e = next(x for x in u["employees"] if x["name"] == "Alice")
    assert e["pieces"] == 3 and e["active_days"] == 1 and e["standard_minutes_produced"] > 0
    assert u["assumptions"]["working_day_minutes"] == 480


def test_inventory_intel_flags_low_stock(client, H, F, db):
    db.execute(text("update inventory_items set min_stock = quantity + 1 where id = (select min(id) from inventory_items)"))
    db.commit()
    inv = client.get("/owner/inventory", headers=H["owner"]).json()
    assert len(inv["below_minimum"]) == 1 and "unit prices are not stored" in inv["note"]


def test_finance_flow_keeps_actual_and_estimate_apart(client, H, F, db):
    oid = F["order"]["id"]
    p = client.get(f"/owner/finance/orders/{oid}", headers=H["owner"]).json()
    assert p["complete"] is False and p["contribution_actual"] is None and "customer price not entered" in p["missing"]
    assert client.put(f"/owner/finance/orders/{oid}/price", headers=H["admin"], json={"customer_price": 100}).status_code == 403
    assert client.put(f"/owner/finance/orders/{oid}/price", headers=H["owner"], json={"customer_price": -1}).status_code == 422
    r = client.put(f"/owner/finance/orders/{oid}/price", headers=H["owner"], json={"customer_price": 1000})
    assert r.json()["customer_price"] == 1000 and r.json()["contribution_actual"] is None        # price alone is not a margin
    body = {"kind": "material", "basis": "estimate", "amount": 300}
    assert client.post(f"/owner/finance/orders/{oid}/costs", headers=H["owner"], json=body).status_code == 201
    r = client.get(f"/owner/finance/orders/{oid}", headers=H["owner"]).json()
    assert r["contribution_actual"] is None and r["contribution_if_estimates_used"] == 700 and "only estimated costs entered" in r["missing"]
    eid = client.post(f"/owner/finance/orders/{oid}/costs", headers=H["owner"], json={"kind": "labour", "basis": "actual", "amount": 250.5}).json()["id"]
    r = client.get(f"/owner/finance/orders/{oid}", headers=H["owner"]).json()
    assert r["actual_cost"] == 250.5 and r["contribution_actual"] == 749.5 and r["margin_pct_actual"] == 75.0
    assert r["estimated_by_kind"] == {"material": 300.0} and r["actual_by_kind"] == {"labour": 250.5}
    assert client.post(f"/owner/finance/orders/{oid}/costs", headers=H["owner"], json={"kind": "tea", "basis": "actual", "amount": 1}).status_code == 422
    assert client.post(f"/owner/finance/orders/{oid}/costs", headers=H["owner"], json={"kind": "other", "basis": "guess", "amount": 1}).status_code == 422
    assert client.post(f"/owner/finance/orders/{oid}/costs", headers=H["owner"], json={"kind": "other", "basis": "actual", "amount": -5}).status_code == 422
    assert client.post(f"/owner/finance/costs/{eid}/void", headers=H["owner"], json={"reason": "x"}).status_code == 422     # reason needed
    assert client.post(f"/owner/finance/costs/{eid}/void", headers=H["owner"], json={"reason": "entered twice"}).status_code == 200
    r = client.get(f"/owner/finance/orders/{oid}", headers=H["owner"]).json()
    assert r["actual_cost"] is None and [e["voided"] for e in r["entries"]] == [False, True]          # history kept
    assert client.post(f"/owner/finance/costs/{eid}/void", headers=H["owner"], json={"reason": "again"}).status_code == 409
    acts = {l["action"] for l in client.get("/audit", headers=H["owner"]).json()}
    assert {"finance.price", "finance.cost_add", "finance.cost_void"} <= acts
    assert db.execute(text("select count(*) from order_costs")).scalar() == 2                           # nothing deleted


def test_revenue_expenses_use_only_entered_data(client, H, F, db):
    oid = F["order"]["id"]
    assert client.get("/owner/finance/revenue-expenses", headers=H["owner"]).json()["months"] == []
    client.put(f"/owner/finance/orders/{oid}/price", headers=H["owner"], json={"customer_price": 500})
    client.post(f"/owner/finance/orders/{oid}/costs", headers=H["owner"], json={"kind": "outsourced", "basis": "actual", "amount": 120})
    client.post(f"/owner/finance/orders/{oid}/costs", headers=H["owner"], json={"kind": "material", "basis": "estimate", "amount": 999})
    db.execute(text("update orders set status='completed' where id=:i"), {"i": oid}); db.commit()
    m = client.get("/owner/finance/revenue-expenses", headers=H["owner"]).json()
    assert len(m["months"]) == 1 and m["months"][0]["revenue_completed_orders"] == 500 and m["months"][0]["actual_expenses"] == 120


def test_csv_export_permissions_and_formula_guard(client, H, F):
    r = client.get("/owner/export/bottlenecks.csv", headers=H["owner"])
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv") and "attachment" in r.headers["content-disposition"]
    assert r.text.splitlines()[0].startswith("process,")
    assert client.get("/owner/export/profitability.csv", headers=H["admin"]).status_code == 403
    assert client.get("/owner/export/profitability.csv", headers=H["owner"]).status_code == 200
    assert client.get("/owner/export/nope.csv", headers=H["owner"]).status_code == 404
    assert client.get("/owner/export/bottlenecks.csv", headers=H["employee"]).status_code == 403
    assert owner_api._cell("=HYPERLINK(1)") == "'=HYPERLINK(1)" and owner_api._cell("+1") == "'+1" and owner_api._cell("ok") == "ok"
    assert any(l["action"] == "owner.export" for l in client.get("/audit", headers=H["owner"]).json())


# ------------------------------------------------------------------ browser sessions / security
WEB = {"X-Tantra-Web": "1"}


def web_login(client, user="owner", pw=None):
    return client.post("/auth/web/login", json={"username": user, "password": pw or "Passw0rd!x", "device_name": "Chrome"})


def test_web_login_cookie_flags_and_refresh_flow(client, H):
    r = web_login(client)
    assert r.status_code == 200 and r.json()["access_token"] and "refresh_token" not in r.json()            # refresh token never in the body
    sc = r.headers["set-cookie"].lower()
    assert "httponly" in sc and "samesite=strict" in sc and "path=/auth/web" in sc and "secure" not in sc       # plain http in tests
    at = r.json()["access_token"]
    assert client.get("/owner/overview", headers={"Authorization": f"Bearer {at}"}).status_code == 200
    assert client.post("/auth/web/refresh").status_code == 403                                                  # needs the custom header
    r2 = client.post("/auth/web/refresh", headers=WEB)
    assert r2.status_code == 200 and r2.json()["access_token"]
    assert client.post("/auth/web/logout", headers=WEB).status_code == 204
    assert client.post("/auth/web/refresh", headers=WEB).status_code == 401


def test_web_login_secure_cookie_over_https(client, H):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app, base_url="https://testserver") as c:
        r = c.post("/auth/web/login", json={"username": "owner", "password": "Passw0rd!x"})
        assert r.status_code == 200 and "secure" in r.headers["set-cookie"].lower()
        assert "strict-transport-security" in r.headers


def test_account_without_permissions_cannot_use_browser_app(client, H, db):
    """V4.0 changed this rule: the desktop app now serves every role (employee mode, developer mode), so the browser gate is
    'the role has at least one permission'. A role with none is still refused, its session revoked, and the refusal audited."""
    from app.models import Role
    db.add(Role(name="nobody", rank=1)); db.commit()
    from tests.conftest import make_user
    make_user(db, "nobody1", "nobody")
    r = web_login(client, "nobody1")
    assert r.status_code == 403 and "no permissions" in r.json()["detail"]
    assert client.post("/auth/web/refresh", headers=WEB).status_code == 401
    assert any(l["action"] == "web_login_denied" for l in client.get("/audit", headers=H["owner"]).json())


def test_employees_can_sign_in_to_the_desktop_app(client, H):
    assert web_login(client, "employee").status_code == 200


def test_web_session_expires_after_configured_hours(client, H, db):
    assert web_login(client).status_code == 200
    db.execute(text("update user_sessions set created_at = now() - interval '13 hours' where device_name like 'web:%'")); db.commit()
    assert client.post("/auth/web/refresh", headers=WEB).status_code == 401


def test_mobile_refresh_token_cannot_be_used_in_browser_cookie_path(client, H):
    t = client.post("/auth/login", json={"username": "owner", "password": "Passw0rd!x", "device_name": "phone"}).json()
    client.cookies.set("tantra_rt", t["refresh_token"], path="/auth/web")
    assert client.post("/auth/web/refresh", headers=WEB).status_code == 401                                    # session is not a web session


def test_https_can_be_required(client, H, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "web_require_https", True)
    r = web_login(client)
    assert r.status_code == 403 and "https" in r.json()["detail"]


def test_login_failures_are_audited_without_passwords_and_monitored(client, H):
    for _ in range(3):
        assert client.post("/auth/login", json={"username": "alice_x", "password": "SuperSecret123!"}).status_code == 401
    assert client.post("/auth/login", json={"username": "owner", "password": "wrong-pass-1"}).status_code == 401
    r = client.get("/owner/security/login-failures", headers=H["owner"]).json()
    assert r["failures"] == 4 and ("alice_x", 3) in [tuple(x) for x in r["by_username"]]
    assert all(x["ip"] for x in r["recent"]) and "SuperSecret123" not in str(r) and "wrong-pass-1" not in str(r)
    assert client.get("/owner/security/login-failures", headers=H["admin"]).status_code == 403                 # audit.read is owner-only
    assert "SuperSecret123" not in str(client.get("/audit", headers=H["owner"]).json())


def test_lockout_still_works_and_is_audited(client, H):
    for _ in range(5):
        client.post("/auth/login", json={"username": "employee", "password": "nope-nope-1"})
    assert client.post("/auth/login", json={"username": "employee", "password": "nope-nope-1"}).status_code == 423
    reasons = {x["reason"] for x in client.get("/owner/security/login-failures", headers=H["owner"]).json()["recent"]}
    assert {"bad password", "account locked", "locked"} <= reasons


def test_security_headers(client):
    r = client.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY" and r.headers["referrer-policy"] == "no-referrer"
    c = client.get("/owner-console/")
    assert c.status_code == 200 and "script-src 'self'" in c.headers["content-security-policy"] and c.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in c.headers["content-security-policy"]


def test_migration_0014_roundtrip(client, H, F):
    from alembic import command
    from alembic.config import Config
    from app.core.db import engine
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0013")
    with engine.begin() as c:
        assert c.execute(text("select to_regclass('order_costs')")).scalar() is None
        assert c.execute(text("select count(*) from components")).scalar() == 3
    command.upgrade(cfg, "head")
