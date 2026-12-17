"""V4.0: desktop app hosting, browser sign-in for every role, Help Centre API and content integrity."""
import json
import re
from pathlib import Path
import pytest
from sqlalchemy import select
from app.models import Permission, Role
from tests.conftest import login, make_user

CONTENT = Path(__file__).resolve().parents[1] / "app" / "help" / "content"
# help ids the desktop navigation / pages link to (kept in step with src/lib/nav.ts)
UI_HELP_IDS = ["owner-dashboard", "employee-my-work", "admin-orders", "admin-excel-import", "admin-workflow", "admin-employees", "admin-departments",
               "admin-inventory", "admin-sheets", "admin-machines", "admin-quality", "admin-drawing-vault", "admin-qr-labels", "owner-notifications",
               "owner-reports", "owner-profitability", "admin-storage", "owner-audit", "developer-console", "owner-settings"]
UI_TUTORIALS = ["first-login", "first-order", "first-excel-import", "first-drawing-folder", "first-assignment", "first-inventory-transaction",
                "employee-first-task", "developer-first-look"]


# ---- hosting -------------------------------------------------------------------------------------------------
def test_desktop_app_is_served_by_fastapi_with_strict_headers(client):
    r = client.get("/desktop/")
    assert r.status_code == 200 and "<div id=\"root\">" in r.text
    csp = r.headers["content-security-policy"]
    assert "default-src 'self'" in csp and "script-src 'self'" in csp and "frame-ancestors 'none'" in csp and "unsafe-eval" not in csp
    assert r.headers["cache-control"] == "no-store" and r.headers["x-frame-options"] == "DENY"
    assert client.get("/desktop", follow_redirects=False).status_code in (307, 308)


def test_desktop_spa_fallback_assets_and_no_path_traversal(client):
    assert "<div id=\"root\">" in client.get("/desktop/orders/12").text           # client-side route -> index.html
    assert client.get("/desktop/version.json").json()["version"] == "4.3.0"
    js = re.search(r'src="(/desktop/assets/[^"]+\.js)"', client.get("/desktop/").text).group(1)
    a = client.get(js)
    assert a.status_code == 200 and "javascript" in a.headers["content-type"]
    assert "content-security-policy" in a.headers                                      # assets carry the policy too
    for evil in ("/desktop/..%2f..%2fmain.py", "/desktop/%2e%2e/%2e%2e/.env", "/desktop/../../.env"):
        r = client.get(evil)
        assert "SECRET_KEY" not in r.text and "def " not in r.text[:200]


def test_previous_owner_console_still_available(client):
    assert client.get("/owner-console/").status_code == 200


def test_desktop_bundle_contains_no_secrets():
    root = Path(__file__).resolve().parents[1] / "app" / "web" / "desktop"
    blob = "".join(p.read_text(errors="ignore") for p in root.rglob("*") if p.is_file() and p.suffix in (".js", ".html", ".css", ".json"))
    for bad in ("SECRET_KEY", "DATABASE_URL", "postgresql://", "password_hash", "tantra_dev_pw"):
        assert bad not in blob, bad


# ---- browser sign-in for every role -------------------------------------------------------------------------
def web_login(client, user, pw="Passw0rd!x"):
    return client.post("/auth/web/login", json={"username": user, "password": pw, "device_name": "Chrome"})


def test_every_role_can_use_the_browser_app_but_a_role_without_permissions_cannot(client, H, users, db):
    for who in ("owner", "admin", "employee"):
        r = web_login(client, who); assert r.status_code == 200, (who, r.text)
        assert "set-cookie" in r.headers and "httponly" in r.headers["set-cookie"].lower() and "samesite=strict" in r.headers["set-cookie"].lower()
    make_user(db, "devw", "developer")
    assert web_login(client, "devw").status_code == 200
    db.add(Role(name="nobody", rank=1)); db.commit()
    make_user(db, "nobody1", "nobody")
    r = web_login(client, "nobody1")
    assert r.status_code == 403 and "no permissions" in r.json()["detail"]


def test_tailscale_style_access_alone_grants_nothing(client):
    # reaching the server (what a Tailscale connection gives) is not authorisation
    for p in ("/orders", "/users", "/dev/health", "/help/guides", "/owner/overview"):
        assert client.get(p).status_code == 401, p


def test_web_logout_requires_the_csrf_header_and_really_ends_the_session(client, users):
    r = web_login(client, "owner"); assert r.status_code == 200
    assert client.post("/auth/web/logout").status_code in (400, 403)                      # no X-Tantra-Web header -> refused
    assert client.post("/auth/web/refresh", headers={"X-Tantra-Web": "1"}).status_code == 200
    assert client.post("/auth/web/logout", headers={"X-Tantra-Web": "1"}).status_code == 204
    assert client.post("/auth/web/refresh", headers={"X-Tantra-Web": "1"}).status_code == 401


def test_developer_cannot_set_a_weak_password_when_changing_it(client, db, users):
    make_user(db, "devpw", "developer", password="Str0ngDevPassw0rd")
    h = login(client, "devpw", "Str0ngDevPassw0rd")
    assert client.post("/auth/change-password", json={"old_password": "Str0ngDevPassw0rd", "new_password": "short1234"}, headers=h).status_code == 422
    assert client.post("/auth/change-password", json={"old_password": "Str0ngDevPassw0rd", "new_password": "An0therStrongOne1"}, headers=h).status_code == 204


# ---- help centre ---------------------------------------------------------------------------------------------
def test_help_requires_login(client):
    assert client.get("/help/guides").status_code == 401


def test_help_guides_are_filtered_by_role(client, H, users, db):
    ids = lambda who: {g["id"] for g in client.get("/help/guides", headers=H[who]).json()}
    owner, admin, emp = ids("owner"), ids("admin"), ids("employee")
    assert "developer-guide" in owner and "developer-guide" not in admin and "developer-guide" not in emp
    assert "employee-my-work" in emp and "admin-excel-import" not in emp and "owner-profitability" not in emp
    assert "admin-excel-import" in admin and "owner-profitability" not in admin
    assert "owner-settings" in emp and "owner-notifications" in emp                          # 'all' guides
    make_user(db, "devh", "developer"); dh = login(client, "devh")
    d = {g["id"] for g in client.get("/help/guides", headers=dh).json()}
    assert "developer-console" in d and "admin-excel-import" not in d and "owner-profitability" not in d
    assert client.get("/help/guides/developer-guide", headers=H["employee"]).status_code == 404
    assert client.get("/help/guides/developer-guide", headers=H["owner"]).status_code == 200


def test_help_search_by_feature_problem_error_message_and_role(client, H):
    s = lambda q, who="admin", **k: [g["id"] for g in client.get("/help/guides", params={"q": q, **k}, headers=H[who]).json()]
    assert s("bending")[0] in ("admin-excel-import", "admin-workflow")
    assert "admin-excel-import" in s("Import file larger than 10 MB")                      # error message
    assert "admin-employees" in s("delete") and "admin-employees" in s("This account has history")
    assert "admin-drawing-vault" in s("DRAWING_ALLOWED_ROOTS")
    assert s("zzzz-no-such-thing") == []
    assert all(client.get(f"/help/guides/{i}", headers=H["admin"]).status_code == 200 for i in s("pdf"))
    assert "employee-offline" in s("offline", who="employee")
    assert client.get("/help/guides", params={"module": "excel"}, headers=H["admin"]).json()[0]["id"] == "admin-excel-import"


def test_help_ids_are_validated_not_used_as_paths(client, H):
    for bad in ("../../app/main", "..%2f..%2fREADME", "A B", "x" * 80, ".env"):
        assert client.get(f"/help/guides/{bad}", headers=H["owner"]).status_code in (404, 422)


def test_tutorials_for_roles(client, H):
    emp = {t["id"] for t in client.get("/help/tutorials", headers=H["employee"]).json()}
    assert "employee-first-task" in emp and "first-excel-import" not in emp and "first-login" in emp
    t = client.get("/help/tutorials/first-excel-import", headers=H["admin"]).json()
    assert t["steps"] and all({"title", "body"} <= set(s) for s in t["steps"])
    assert client.get("/help/tutorials/first-excel-import", headers=H["employee"]).status_code == 404


# ---- content integrity ---------------------------------------------------------------------------------------
def _guides():
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted((CONTENT / "guides").glob("*.json"))]


def test_every_guide_is_complete_and_consistent():
    gs = _guides(); ids = [g["id"] for g in gs]
    assert len(ids) == len(set(ids)) and len(gs) >= 30
    tut = {json.loads(f.read_text())["id"] for f in (CONTENT / "tutorials").glob("*.json")}
    for g in gs:
        for k in ("id", "title", "description", "roles", "module", "version", "steps", "related", "verification"):
            assert g.get(k) not in (None, ""), (g["id"], k) if k != "related" else True
        assert set(g["roles"]) <= {"owner", "admin", "employee", "developer", "all"}, g["id"]
        assert g["version"] == "4.0.0" and g["verification"] in ("tested", "source-reviewed")
        assert g["steps"] and all(s["title"] and s["body"] for s in g["steps"]), g["id"]
        assert set(g["related"]) <= set(ids), (g["id"], set(g["related"]) - set(ids))
        assert not g.get("tutorial") or g["tutorial"] in tut, g["id"]
        assert re.fullmatch(r"[a-z0-9][a-z0-9-]{1,60}", g["id"])


def test_every_screen_help_link_and_tutorial_exists():
    ids = {g["id"] for g in _guides()}
    assert set(UI_HELP_IDS) <= ids, set(UI_HELP_IDS) - ids
    tut = {json.loads(f.read_text())["id"] for f in (CONTENT / "tutorials").glob("*.json")}
    assert set(UI_TUTORIALS) <= tut, set(UI_TUTORIALS) - tut
    for role in ("owner", "admin", "employee", "developer"):
        assert any(role in g["roles"] and g["id"].endswith("guide") for g in _guides()), role   # a start-here guide per role


def test_help_content_makes_no_claims_about_unbuilt_features():
    text = " ".join(json.dumps(g).lower() for g in _guides())
    for banned in ("sql console", "run sql", "restore from the app", "automatic update", "cloud"):
        if banned in text:
            assert any(neg in text for neg in ("there is no sql console", "not available", "no online update")), banned
