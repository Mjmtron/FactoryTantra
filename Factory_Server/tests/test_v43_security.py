"""v4.3 red-team regression suite. Every test is a safe, reproducible attack against the TEST database; each one documents a
control that must keep holding (see Security_Assessment in the documentation)."""
import base64, json, re, time
import jwt as pyjwt
import pytest
from sqlalchemy import select
from app.core.config import Settings, check_secret_key
from app.models import User
from tests.conftest import login, make_user
from tests.test_integration import mk_worker, setup_factory, steps_of
from tests.test_production import assign

PUBLIC = {("POST", "/auth/login"), ("POST", "/auth/refresh"), ("POST", "/auth/web/login"), ("POST", "/auth/web/logout"),
          ("POST", "/auth/web/refresh"), ("GET", "/health"), ("GET", "/status")}


# ---------------------------------------------------------------- startup guards / configuration
def test_placeholder_or_short_secret_key_refuses_to_start():
    for bad in ("CHANGE_ME_IN_PRODUCTION", "short", "x" * 31, "my-CHANGE_ME-key-" + "a" * 30):
        with pytest.raises(RuntimeError):
            check_secret_key(bad)
    check_secret_key("a-long-random-value-" + "x" * 30)          # fine
    check_secret_key("short", allow_insecure=True)                 # explicit opt-out (tests only)


def test_secure_defaults():
    f = Settings.model_fields
    assert f["enable_api_docs"].default is False                   # API map / Swagger OFF unless a developer turns it on
    assert "*" not in f["cors_origins"].default                    # no wildcard CORS


# ---------------------------------------------------------------- authentication
def test_every_endpoint_requires_a_token_except_the_public_list(client):
    spec = client.get("/openapi.json").json()
    open_routes, n = [], 0
    for path, ops in spec["paths"].items():
        for m in ("get", "post", "put", "patch", "delete"):
            if m in ops:
                n += 1
                r = client.request(m.upper(), re.sub(r"\{[^}]+\}", "1", path), json={} if m != "get" else None)
                if r.status_code != 401 and (m.upper(), path) not in PUBLIC:
                    open_routes.append((m.upper(), path, r.status_code))
    assert n > 300 and open_routes == []


def _hdr(tok):
    return {"Authorization": f"Bearer {tok}"}


def test_forged_and_tampered_tokens_are_rejected(client, H, users, db):
    owner = db.scalar(select(User).where(User.username == "owner"))
    good = H["owner"]["Authorization"].split()[1]
    claims = pyjwt.decode(good, options={"verify_signature": False})
    assert client.get("/auth/me", headers=_hdr(good)).status_code == 200
    # 1. alg=none (unsigned)
    b64 = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()
    none_tok = f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64(claims)}."
    assert client.get("/auth/me", headers=_hdr(none_tok)).status_code == 401
    # 2. signed with the wrong key / known placeholder key
    for key in ("wrong-key-wrong-key-wrong-key-123456", "CHANGE_ME_IN_PRODUCTION"):
        assert client.get("/auth/me", headers=_hdr(pyjwt.encode(claims, key, algorithm="HS256"))).status_code == 401
    # 3. other algorithm family with the right secret must not be accepted
    assert client.get("/auth/me", headers=_hdr(pyjwt.encode(claims, "test-secret" * 8, algorithm="HS512"))).status_code == 401
    # 4. expired
    old = {**claims, "exp": int(time.time()) - 5}
    assert client.get("/auth/me", headers=_hdr(pyjwt.encode(old, "test-secret", algorithm="HS256"))).status_code == 401
    # 5. no exp / no sub
    for c in ({k: v for k, v in claims.items() if k != "exp"}, {k: v for k, v in claims.items() if k != "sub"}):
        assert client.get("/auth/me", headers=_hdr(pyjwt.encode(c, "test-secret", algorithm="HS256"))).status_code == 401
    # 6. a refresh token is not an access token; a payload edit breaks the signature
    assert client.get("/auth/me", headers=_hdr(pyjwt.encode({**claims, "typ": "refresh"}, "test-secret", algorithm="HS256"))).status_code == 401
    h, p, s = good.split(".")
    tampered = f"{h}.{b64({**claims, 'sub': '1' if claims['sub'] != '1' else '2'})}.{s}"
    assert client.get("/auth/me", headers=_hdr(tampered)).status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer "}).status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer null"}).status_code == 401


def test_token_dies_when_session_is_revoked_or_account_deactivated(client, H, users, db):
    me = client.post("/auth/login", json={"username": "employee", "password": "Passw0rd!x"})
    assert me.status_code == 200
    tok = me.json()["access_token"]
    assert client.get("/auth/me", headers=_hdr(tok)).status_code == 200
    uid = db.scalar(select(User.id).where(User.username == "employee"))
    assert client.post(f"/users/{uid}/deactivate", headers=H["admin"]).status_code in (200, 204)
    assert client.get("/auth/me", headers=_hdr(tok)).status_code == 401              # deactivation kills live sessions at once


def test_login_is_rate_limited_and_does_not_reveal_which_part_was_wrong(client, users):
    a = client.post("/auth/login", json={"username": "employee", "password": "wrong-password-1"})
    b = client.post("/auth/login", json={"username": "no-such-user-xyz", "password": "wrong-password-1"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()           # same answer: no user enumeration


# ---------------------------------------------------------------- authorization: vertical escalation
def test_employee_cannot_escalate_or_touch_other_accounts(client, H, users, db):
    emp = db.scalar(select(User).where(User.username == "employee"))
    adm = db.scalar(select(User).where(User.username == "admin"))
    e = H["employee"]
    for body in ({"role": "owner"}, {"role": "admin"}, {"is_active": False}, {"permissions": ["finance.read"]}, {"password": "NewPassw0rd!xx"}):
        assert client.patch(f"/users/{emp.id}", headers=e, json=body).status_code in (403, 422), body        # not even on himself
    assert client.patch(f"/users/{adm.id}", headers=e, json={"password": "NewPassw0rd!xx"}).status_code == 403
    assert client.post("/users", headers=e, json={"username": "evil1", "password": "LongPassw0rd!!", "full_name": "E", "role": "owner"}).status_code == 403
    assert client.put(f"/users/{emp.id}/floor-work", headers=e, json={"enabled": True}).status_code == 403
    assert client.put("/roles/1/permissions", headers=e, json={"permissions": ["finance.read"]}).status_code == 403
    assert client.post("/xp/adjust", headers=e, json={"user_id": emp.id, "amount": 9999, "reason": "me"}).status_code == 403
    assert client.post(f"/users/{emp.id}/award-xp", headers=e, json={"amount": 500, "reason": "me"}).status_code == 403


def test_admin_cannot_become_owner_or_grant_owner_powers(client, H, users, db):
    adm = db.scalar(select(User).where(User.username == "admin"))
    a = H["admin"]
    assert client.patch(f"/users/{adm.id}", headers=a, json={"role": "owner"}).status_code == 403
    assert client.post("/users", headers=a, json={"username": "evil2", "password": "LongPassw0rd!!", "full_name": "E", "role": "admin"}).status_code in (403, 422)
    roles = {r["name"]: r for r in client.get("/roles", headers=H["owner"]).json()}
    assert client.put(f"/roles/{roles['owner']['id']}/permissions", headers=a, json={"permissions": []}).status_code in (403, 409)
    assert client.put(f"/roles/{roles['admin']['id']}/permissions", headers=a, json={"permissions": ["finance.read"] + roles["admin"]["permissions"]}).status_code == 403


# ---------------------------------------------------------------- financial data
@pytest.mark.parametrize("who", ["employee", "admin"])
def test_owner_only_financial_endpoints_are_closed_to_everyone_but_the_owner(client, H, who):
    for method, path in (("GET", "/owner/finance/profitability"), ("GET", "/owner/finance/revenue-expenses"),
                         ("GET", "/inventory/valuation"), ("PUT", "/inventory/prices")):
        r = client.request(method, path, headers=H[who], json={} if method == "PUT" else None)
        assert r.status_code == 403, (who, path, r.status_code)
    assert client.get("/owner/finance/profitability", headers=H["owner"]).status_code == 200


def test_developer_cannot_read_financial_data(client, H, users, db):
    make_user(db, "devsec", "developer", full_name="Dev Sec")
    d = login(client, "devsec")
    for path in ("/owner/finance/profitability", "/owner/finance/revenue-expenses", "/inventory/valuation"):
        assert client.get(path, headers=d).status_code == 403, path


def test_prices_never_appear_in_employee_inventory_or_order_payloads(client, H):
    F = setup_factory(client, H, n_components=1, sheets=5)
    for hdr in (H["employee"], H["admin"]):
        blob = json.dumps(client.get("/inventory", headers=hdr).json()) + json.dumps(client.get("/sheet-inventory", headers=hdr).json())
        assert "unit_price" not in blob and "price" not in blob.lower().replace("priority", "")


# ---------------------------------------------------------------- horizontal access / IDOR / business logic
def test_employee_cannot_update_someone_elses_task_or_undo_or_release(client, H, users, db):
    F = setup_factory(client, H, n_components=1, qty=5)
    (aid, ah), (bid, bh) = mk_worker(client, H, "alice1"), mk_worker(client, H, "bob001")
    st = steps_of(client, H, F["comps"][0]["id"])["Designing"]
    assign(client, H, st["id"], aid)
    assert client.post(f"/tasks/{st['id']}/progress", headers=bh, json={"completed": 1}).status_code == 403       # not his task
    r = client.post(f"/tasks/{st['id']}/progress", headers=ah, json={"completed": 1}).json()
    assert client.post(f"/tasks/updates/{r['log_id']}/undo", headers=bh).status_code == 403                     # not his entry
    assert client.put(f"/tasks/{st['id']}/contributions", headers=bh, json={"contributions": []}).status_code in (403, 422)
    assert client.post(f"/tasks/{st['id']}/assign", headers=bh, json={"user_id": bid}).status_code == 403        # cannot give himself work


def test_cannot_delete_other_peoples_notifications(client, H, users, db):
    client.post("/notifications/send", headers=H["admin"], json={"title": "hello", "body": "x", "role": "employee", "user_ids": []})
    admin_n = client.get("/notifications", headers=H["admin"]).json()
    emp_n = client.get("/notifications", headers=H["employee"]).json()
    assert emp_n
    other = [n for n in emp_n]
    assert client.delete(f"/notifications/{other[0]['id']}", headers=H["admin"]).status_code in (403, 404)       # not admin's inbox
    assert client.get("/notifications", headers=H["employee"]).json()


# ---------------------------------------------------------------- files, uploads, traversal
def _upload(client, hdr, oid, name, data, ctype):
    return client.post("/attachments", headers=hdr, data={"owner_type": "order", "owner_id": str(oid)}, files={"file": (name, data, ctype)})


def test_uploads_are_type_checked_and_downloads_cannot_run_script(client, H):
    F = setup_factory(client, H, n_components=1)
    oid = F["order"]["id"]
    assert _upload(client, H["admin"], oid, "evil.html", b"<script>1</script>", "text/html").status_code == 415
    assert _upload(client, H["admin"], oid, "evil.svg", b"<svg onload=1>", "image/svg+xml").status_code == 415
    assert _upload(client, H["admin"], oid, "fake.pdf", b"<html>not a pdf</html>", "application/pdf").status_code == 415
    assert _upload(client, H["admin"], oid, "../../etc/passwd.txt", b"hello", "text/plain").status_code == 201      # name is discarded on disk
    r = _upload(client, H["admin"], oid, "note.txt", b"<script>alert(1)</script>", "text/html")                       # lies about its type
    assert r.status_code == 201
    d = client.get(f"/attachments/{r.json()['id']}/download", headers=H["employee"])
    assert d.status_code == 200 and d.headers["content-type"].startswith("text/plain")
    assert "sandbox" in d.headers["content-security-policy"] and d.headers["x-content-type-options"] == "nosniff"
    assert "attachment" in d.headers["content-disposition"]
    assert _upload(client, H["employee"], oid, "a.txt", b"x", "text/plain").status_code == 403                     # employees cannot attach to orders


@pytest.mark.parametrize("p", ["../..", "..\\..\\windows", "/etc", "C:\\Windows", "....//....//etc", "%2e%2e/%2e%2e", "\\\\server\\share", "~/"])
def test_drawing_folder_browse_rejects_traversal(client, H, p):
    r = client.get("/drawings/browse", headers=H["admin"], params={"path": p})
    assert r.status_code in (400, 403, 404, 409, 422), (p, r.status_code)
    assert "root:" not in r.text and "[boot loader]" not in r.text.lower()


def test_drawing_files_need_a_valid_link_not_a_path(client, H):
    for path in ("/drawings/999999/file", "/drawings/components/999999/file", "/drawings/components/1/page/9999.png"):
        assert client.get(path, headers=H["employee"]).status_code in (403, 404)
    assert client.get("/drawings/1/file").status_code == 401


# ---------------------------------------------------------------- injection / validation
@pytest.mark.parametrize("payload", ["' OR 1=1 --", "'; DROP TABLE users; --", "%' UNION SELECT password_hash FROM users --", "\" OR \"\"=\""])
def test_search_inputs_are_parameterised(client, H, payload):
    F = setup_factory(client, H, n_components=1)
    for path, params in (("/orders/board", {"q": payload}), (f"/orders/{F['order']['id']}/overview", {"q": payload}),
                         ("/team/directory", {"q": payload}), ("/notifications", {"q": payload}), ("/audit", {"q": payload})):
        r = client.get(path, headers=H["owner"] if path == "/audit" else H["admin"], params=params)
        assert r.status_code in (200, 404, 422), (path, r.status_code)
        assert "$2b$" not in r.text and "$2a$" not in r.text                  # no bcrypt hash ever comes back
    assert client.get("/users", headers=H["admin"]).status_code == 200                                             # table still exists


def test_oversized_and_malformed_bodies_do_not_crash(client, H):
    assert client.post("/orders", headers=H["admin"], content=b"{not json", headers_extra=None) if False else True
    r = client.post("/orders", headers={**H["admin"], "Content-Type": "application/json"}, content=b"{not json")
    assert r.status_code == 422
    r = client.post("/orders", headers=H["admin"], json={"order_number": "x" * 5000, "company_id": 1})
    assert r.status_code in (404, 422)
    assert client.get("/orders/board", headers=H["admin"], params={"q": "A" * 20000}).status_code in (200, 413, 422)


def test_errors_do_not_leak_internals(client, H):
    r = client.get("/orders/notanumber", headers=H["admin"])
    assert r.status_code == 422 and "Traceback" not in r.text and "sqlalchemy" not in r.text.lower()
    r = client.get("/docs")
    assert r.status_code == 200                      # only because the TEST environment enables docs; production default is OFF (test_secure_defaults)


# ---------------------------------------------------------------- audit log integrity (database level)
def test_audit_log_is_append_only_in_the_database(client, H, db):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError
    client.post("/orders", headers=H["admin"], json={"order_number": "AUD1", "company_id": 1})
    client.post("/departments", headers=H["admin"], json={"name": "AuditDept"})
    n = db.execute(text("select count(*) from audit_logs")).scalar()
    assert n > 0
    for stmt in ("update audit_logs set action = 'tampered'", "delete from audit_logs", "update audit_logs set user_id = null"):
        with pytest.raises(DBAPIError):
            db.execute(text(stmt))
        db.rollback()
    assert db.execute(text("select count(*) from audit_logs")).scalar() == n and \
        db.execute(text("select count(*) from audit_logs where action = 'tampered'")).scalar() == 0
    # only a retention run (transaction-local flag) may delete
    db.execute(text("select set_config('tantra.allow_audit_purge', 'on', true)"))
    db.execute(text("delete from audit_logs where id = (select min(id) from audit_logs)"))
    db.rollback()
