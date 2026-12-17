"""V4.0 Developer role, Developer Console API, redaction, owner/developer exclusions."""
import pytest
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import AuditLog, ErrorEvent, Role, User
from app.services import devtools as dt
from tests.conftest import login, make_user


@pytest.fixture()
def dev(client, users, db):
    make_user(db, "dev1", "developer", full_name="Dev One")
    return login(client, "dev1")


def test_developer_has_operational_access_but_not_owner_only_permissions(db, users):
    """v4.3 (replaces the V4.0 'technical only' rule): the developer runs the factory like the owner, minus money and irreversible acts."""
    r = db.scalar(select(Role).where(Role.name == "developer"))
    codes = {p.code for p in r.permissions}
    assert any(c.startswith("dev.") for c in codes)
    for operational in ("orders.write", "inventory.write", "employees.write", "system.configure", "production.update_any",
                        "materials.configure", "audit.read", "tasks.assign", "jobtitles.write", "dashboard.owner"):
        assert operational in codes, operational
    for owner_only in ("finance.read", "finance.write", "users.delete"):
        assert owner_only not in codes, owner_only


def test_owner_does_not_automatically_get_dev_permissions(db, users):
    owner = db.scalar(select(Role).where(Role.name == "owner"))
    assert not any(p.code.startswith("dev.") for p in owner.permissions)
    admin = db.scalar(select(Role).where(Role.name == "admin"))
    assert not any(p.code.startswith("dev.") for p in admin.permissions)


def test_everyone_else_is_refused(client, H):
    for who in ("owner", "admin", "employee"):
        assert client.get("/dev/health", headers=H[who]).status_code == 403
        assert client.get("/dev/errors", headers=H[who]).status_code == 403
    assert client.get("/dev/health").status_code == 401


def test_developer_reaches_operations_but_not_finance(client, dev):
    for path in ("/orders", "/owner/overview", "/users", "/departments", "/machines"):
        assert client.get(path, headers=dev).status_code == 200, path
    for path in ("/owner/finance/profitability", "/owner/finance/revenue-expenses"):
        assert client.get(path, headers=dev).status_code == 403, path


def test_health_is_real(client, dev):
    j = client.get("/dev/health", headers=dev).json()
    assert j["postgresql"]["status"] == "ok" and j["postgresql"]["version"]
    assert 0 <= j["cpu_percent"] <= 100 and 0 < j["ram"]["percent"] <= 100 and 0 < j["disk"]["percent"] <= 100
    assert j["server_uptime_s"] > 0 and j["backend"]["version"] == "4.3.0"


def test_public_status_reveals_nothing_sensitive(client):
    j = client.get("/status").json()
    assert set(j) == {"backend", "database", "version"} and j["database"] == "ok"


def test_versions(client, dev):
    j = client.get("/dev/versions", headers=dev).json()
    assert j["backend"] == "4.3.0" and j["database_migration"]["up_to_date"] is True
    assert j["installation"]["version"] == "4.3.0"


def test_redaction():
    s = ('password=hunter2 Authorization: Bearer abcdefghijklmnop token: "xyz123456" '
         "postgresql+psycopg://tantra:supersecretpw@localhost:5432/db mail bob@example.com call +91 98765 43210 "
         "File \"C:\\Factory Tantra\\server\\app\\api\\orders.py\", line 5")
    r = dt.redact(s)
    for leak in ("hunter2", "abcdefghijklmnop", "xyz123456", "supersecretpw", "bob@example.com", "98765", "Factory Tantra\\server"):
        assert leak not in r
    assert "orders.py" in r


def test_error_capture_redacts_and_is_visible(client, dev, db):
    try:
        raise ValueError("boom password=topsecret123 for alice@example.com")
    except ValueError as e:
        dt.record_error("api", e, request_id="abc123", method="GET", path="/x", status_code=500)
    j = client.get("/dev/errors", headers=dev).json()
    assert j["items"][0]["request_id"] == "abc123"
    d = client.get(f"/dev/errors/{j['items'][0]['id']}", headers=dev).json()
    assert "topsecret123" not in d["message"] + d["traceback"] and "alice@example.com" not in d["message"]
    assert "ValueError" in d["traceback"]
    assert client.get("/dev/errors?category=bogus", headers=dev).status_code == 422


def test_unhandled_exception_gets_request_id_and_is_recorded(client, dev, db):
    from app.main import app

    @app.get("/__boom_test")
    def boom():
        raise RuntimeError("kaboom")
    c = type(client)(app, raise_server_exceptions=False)
    r = c.get("/__boom_test")
    assert r.status_code == 500 and r.json()["request_id"] == r.headers["X-Request-ID"]
    rows = db.scalars(select(ErrorEvent).where(ErrorEvent.request_id == r.json()["request_id"])).all()
    assert rows and rows[0].exc_type == "RuntimeError"


def test_routes_and_probe(client, dev):
    routes = client.get("/dev/routes", headers=dev).json()
    assert any(r["path"] == "/dev/health" for r in routes)
    r = client.post("/dev/api-probe", json={"path": "/auth/me"}, headers=dev)
    assert r.status_code == 403                       # /auth is denied
    ok = client.post("/dev/api-probe", json={"path": "/templates/processes"}, headers=dev)
    assert ok.status_code in (200, 404)
    biz = client.post("/dev/api-probe", json={"path": "/owner/finance/profitability"}, headers=dev).json()
    assert biz["status_code"] == 403 and "financial" in biz["diagnosis"]   # probe runs AS the developer
    assert biz["elapsed_ms"] >= 0
    for bad in ("http://evil/x", "/orders/../dev/health", "relative"):
        assert client.post("/dev/api-probe", json={"path": bad}, headers=dev).status_code == 422
    assert client.post("/dev/api-probe", json={"path": "/no/such/route"}, headers=dev).status_code == 404


def test_probe_cannot_probe_itself_or_other_methods(client, dev):
    assert client.post("/dev/api-probe", json={"path": "/dev/health"}, headers=dev).status_code == 403
    # POST-only route is not a registered GET route
    assert client.post("/dev/api-probe", json={"path": "/auth/logout"}, headers=dev).status_code == 403


def test_database_inspector(client, dev):
    j = client.get("/dev/database", headers=dev).json()
    names = {t["table"] for t in j["tables"]}
    assert {"users", "orders", "error_events", "drawing_aliases"} <= names
    assert j["migration"]["up_to_date"] and j["migration"]["current"] == __import__("tests.conftest", fromlist=["x"]).alembic_head()
    assert j["connection"]["status"] == "ok" and j["database_size_bytes"] > 0
    integ = client.get("/dev/database/integrity", headers=dev).json()
    assert integ["ok"] is True and len(integ["checks"]) >= 5


def test_no_sql_console_exists(client, dev):
    paths = {r["path"] for r in client.get("/dev/routes", headers=dev).json()}
    assert not any("sql" in p.lower() or "shell" in p.lower() or "exec" in p.lower() for p in paths)


def test_network_never_claims_tailscale_without_client(client, dev, monkeypatch):
    monkeypatch.setattr(dt, "_tailscale_binary", lambda: None)
    j = client.get("/dev/network", headers=dev).json()
    assert j["tailscale"]["state"] == "unknown" and j["tailscale"]["installed"] is False
    assert "never grants access" in j["authorization_note"]


def test_network_parses_real_client_output(client, dev, monkeypatch):
    import json, subprocess
    fake = {"BackendState": "Running", "Self": {"TailscaleIPs": ["100.64.0.1"], "DNSName": "factory.tail1234.ts.net."},
            "CurrentTailnet": {"Name": "x"}, "Peer": {"a": {"HostName": "owner-pc", "OS": "windows", "Online": True}}}
    monkeypatch.setattr(dt, "_tailscale_binary", lambda: "/fake/tailscale")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, json.dumps(fake), ""))
    j = client.get("/dev/network", headers=dev).json()["tailscale"]
    assert j["state"] == "connected" and j["magicdns_name"] == "factory.tail1234.ts.net" and j["peers"][0]["host"] == "owner-pc"


def test_diagnostics_reports_missing_backup_and_orders_by_severity(client, dev):
    j = client.get("/dev/diagnostics", headers=dev).json()
    keys = [f["key"] for f in j["findings"]]
    assert "no_backup" in keys and j["overall"] == "critical"
    assert all(f["recommendation"] or f["severity"] == "info" for f in j["findings"])


def test_backup_requires_confirmation_and_is_audited(client, dev, db, monkeypatch, tmp_path):
    assert client.post("/dev/maintenance/backup", json={}, headers=dev).status_code == 409
    import scripts.backup as sb
    from app.core.config import get_settings
    f = tmp_path / "tantra_20260101_000000.zip"
    import zipfile
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("db.dump", "x"); z.writestr("MANIFEST.txt", "m")
    monkeypatch.setattr(sb, "make_backup", lambda *a, **k: f)
    r = client.post("/dev/maintenance/backup", json={"confirm": "BACKUP", "reason": "test"}, headers=dev)
    assert r.status_code == 200 and r.json()["name"] == f.name
    acts = [a.action for a in db.scalars(select(AuditLog).order_by(AuditLog.id))]
    assert "dev.backup_start" in acts and "dev.backup_done" in acts
    assert "path" not in r.json() and str(tmp_path) not in r.text


def test_backup_failure_is_reported_not_swallowed(client, dev, db, monkeypatch):
    import scripts.backup as sb
    monkeypatch.setattr(sb, "make_backup", lambda *a, **k: (_ for _ in ()).throw(SystemExit("pg_dump failed: password=abc12345")))
    r = client.post("/dev/maintenance/backup", json={"confirm": "BACKUP"}, headers=dev)
    assert r.status_code == 500 and "abc12345" not in r.text
    assert "dev.backup_failed" in [a.action for a in db.scalars(select(AuditLog))]


def test_restart_needs_confirmation_reason_and_supervisor(client, dev, db, monkeypatch):
    assert client.post("/dev/maintenance/restart-service", json={}, headers=dev).status_code == 409
    assert client.post("/dev/maintenance/restart-service", json={"confirm": "RESTART"}, headers=dev).status_code == 422
    r = client.post("/dev/maintenance/restart-service", json={"confirm": "RESTART", "reason": "testing restart"}, headers=dev)
    assert r.status_code == 409 and "ALLOW_SERVICE_RESTART" in r.json()["detail"]
    assert "dev.restart_refused" in [a.action for a in db.scalars(select(AuditLog))]
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "allow_service_restart", True)
    called = []
    monkeypatch.setattr(dt, "exit_process", lambda: called.append(1))
    import threading
    monkeypatch.setattr(threading, "Timer", lambda s, f: type("T", (), {"start": lambda self: f()})())
    r = client.post("/dev/maintenance/restart-service", json={"confirm": "RESTART", "reason": "testing restart"}, headers=dev)
    assert r.status_code == 200 and called == [1]
    assert "dev.restart" in [a.action for a in db.scalars(select(AuditLog))]


def test_logs_are_redacted_and_audited(client, dev, db):
    import logging
    logging.getLogger("tantra").warning("login failed password=SuperSecret99 for x@y.com")
    j = client.get("/dev/maintenance/logs?lines=50", headers=dev).json()
    assert "SuperSecret99" not in "\n".join(j["lines"])
    assert "dev.logs_view" in [a.action for a in db.scalars(select(AuditLog))]


def test_updates_panel_is_honest(client, dev):
    assert client.get("/dev/maintenance/updates", headers=dev).json()["update_available"] is None


def test_owner_and_developer_never_get_xp_or_tasks(client, users, db):
    make_user(db, "dev2", "developer")
    h = login(client, "dev2")
    assert client.get("/xp/me", headers=h).json() == {"enabled": False}
    assert client.get("/performance/me", headers=h).status_code == 404


def test_owner_preferences_rejected_but_employee_ok(client, H, users):
    body = {"primary_process_id": None, "auto_assign_enabled": True, "max_active_tasks": 3}
    r = client.put(f"/users/{users['owner'].id}/preferences", json=body, headers=H["owner"])
    assert r.status_code == 422 and "no task preferences" in r.json()["detail"]
    g = client.get(f"/users/{users['owner'].id}/preferences", headers=H["owner"]).json()
    assert g["applicable"] is False and g["auto_assign_enabled"] is False
    ok = client.put(f"/users/{users['employee'].id}/preferences", json=body, headers=H["admin"])
    assert ok.status_code == 200 and ok.json()["max_active_tasks"] == 3


def test_owner_never_auto_assigned(db, users):
    from app.services import assignment as asg
    assert asg._perm_ok(users["owner"]) is False and asg._perm_ok(users["employee"]) is True
