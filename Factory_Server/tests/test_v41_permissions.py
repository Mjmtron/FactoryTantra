"""v4.1 permission audit, enforced on the BACKEND for every route (not just hidden navigation links).

1. Every route is classified from its real dependency tree: public / authenticated-only / permission-gated.
2. Only an explicit allow-list of routes may be reachable without logging in.
3. Probe EVERY gated route with the employee token and the admin token: a role that lacks the permission must get 403 (never 200/404/500).
4. Owner-only areas (finance, audit, XP configuration, system configuration) are closed to Admin and Employee.
"""
import re
import pytest
from fastapi.routing import APIRoute
from app.main import app
from app.api.deps import current_user
from app.core.db import SessionLocal
from app.core.permissions import DEFAULT_ROLES, ALL_PERMISSIONS
from app.models import Role, Permission
from sqlalchemy import select

PUBLIC_OK = {"/health", "/status"}      # /status is deliberate (emergency diagnostics when login is impossible); its output is pinned below
SKIP_PREFIX = ("/docs", "/redoc", "/openapi", "/desktop", "/static", "/web")


def _walk(dep, out):
    out.append(dep.call)
    for d in dep.dependencies:
        _walk(d, out)


def _flat_routes():
    """(path, methods, dependant) for every real route. FastAPI >= 0.16x wraps included routers in lazy _IncludedRouter objects."""
    for r in app.routes:
        if isinstance(r, APIRoute):
            yield r.path, r.methods, r.dependant
        elif hasattr(r, "effective_route_contexts"):
            for c in r.effective_route_contexts():
                if getattr(c, "dependant", None) is not None and getattr(c, "path", None):
                    yield c.path, c.methods, c.dependant


def classify():
    rows = []
    for path, methods, dependant in _flat_routes():
        if path.startswith(SKIP_PREFIX):
            continue
        calls = []
        _walk(dependant, calls)
        authed = current_user in calls
        codes = set()
        for c in calls:
            if getattr(c, "__name__", "") == "dep" and c.__closure__:
                for cell in c.__closure__:
                    v = cell.cell_contents
                    if isinstance(v, tuple) and all(isinstance(x, str) for x in v):
                        codes |= set(v)
        for m in methods - {"HEAD", "OPTIONS"}:
            rows.append((m, path, authed, frozenset(codes)))
    return rows


ROUTES = classify()


def test_route_inventory_is_sane():
    gated = [x for x in ROUTES if x[3]]
    assert len(ROUTES) > 250 and len(gated) > 150


def test_only_allow_listed_routes_are_public():
    public = sorted({p for m, p, authed, codes in ROUTES if not authed})
    unexpected = [p for p in public if p not in PUBLIC_OK and not re.match(r"^/(help|health|auth)(/|$)", p)]
    assert unexpected == [], f"Routes reachable WITHOUT logging in: {unexpected}"
    pub = [(m, p) for m, p, a, c in ROUTES if not a]
    assert {p for m, p in pub} <= PUBLIC_OK | {"/auth/login", "/auth/refresh", "/auth/web/login", "/auth/web/logout", "/auth/web/refresh"}


def test_public_status_reveals_nothing_sensitive(client):
    j = client.get("/status").json()
    assert set(j) == {"backend", "database", "version"}


def test_every_gated_permission_exists_in_the_catalogue():
    used = set().union(*(c for *_, c in ROUTES))
    assert used <= set(ALL_PERMISSIONS), used - set(ALL_PERMISSIONS)


def _concrete(path):
    return re.sub(r"\{[^}]+\}", "1", path)


def _role_perms(db, name):
    return {p.code for p in db.scalar(select(Role).where(Role.name == name)).permissions}


@pytest.mark.parametrize("role", ["employee", "admin"])
def test_roles_are_refused_on_every_route_they_lack_permission_for(client, H, role):
    with SessionLocal() as db:
        held = _role_perms(db, role)
    bad = []
    n = 0
    for m, path, authed, codes in ROUTES:
        if not codes or codes <= held:
            continue
        n += 1
        r = client.request(m, _concrete(path), headers=H[role], json={} if m in ("POST", "PUT", "PATCH") else None)
        if r.status_code != 403:
            bad.append((m, path, sorted(codes - held), r.status_code))
    assert n > 20
    assert bad == [], f"{role} is NOT refused (expected 403) on: {bad}"


def test_unauthenticated_requests_are_refused_everywhere(client):
    bad = []
    for m, path, authed, codes in ROUTES:
        if not authed:
            continue
        r = client.request(m, _concrete(path), json={} if m in ("POST", "PUT", "PATCH") else None)
        if r.status_code != 401:
            bad.append((m, path, r.status_code))
    assert bad == [], bad


OWNER_ONLY_CODES = {"finance.read", "finance.write", "audit.read", "xp.configure", "system.configure"}


def test_owner_only_areas_are_closed_to_admin_and_employee(client, H):
    with SessionLocal() as db:
        owner, admin, emp = (_role_perms(db, r) for r in ("owner", "admin", "employee"))
    assert OWNER_ONLY_CODES <= owner
    assert not (OWNER_ONLY_CODES & admin) and not (OWNER_ONLY_CODES & emp)
    routes = [(m, p) for m, p, a, c in ROUTES if c & OWNER_ONLY_CODES]
    assert len(routes) >= 10
    for m, p in routes:
        for role in ("admin", "employee"):
            assert client.request(m, _concrete(p), headers=H[role], json={} if m != "GET" else None).status_code == 403, (role, m, p)
        assert client.request(m, _concrete(p), headers=H["owner"], json={} if m != "GET" else None).status_code != 403, ("owner", m, p)


def test_profitability_is_owner_only_end_to_end(client, H):
    for path in ("/finance/profitability", "/finance/orders/1/profitability"):
        pass
    fin = [(m, p) for m, p, a, c in ROUTES if c & {"finance.read", "finance.write"}]
    assert fin, "no finance routes found"
    for m, p in fin:
        assert client.request(m, _concrete(p), headers=H["admin"], json={} if m != "GET" else None).status_code == 403, (m, p)


def test_the_employee_role_is_least_privilege(client, H):
    with SessionLocal() as db:
        emp = _role_perms(db, "employee")
    assert emp == DEFAULT_ROLES["employee"][1]
    forbidden = {"orders.write", "orders.import", "inventory.write", "employees.write", "tasks.assign", "production.update_any",
                 "reports.read", "audit.read", "finance.read", "drawings.manage", "storage.manage", "xp.adjust", "system.configure"}
    assert not (emp & forbidden)


# ---- login-only routes that touch another person's data or manager-only actions: the handler itself must refuse
def test_employee_cannot_read_or_change_a_colleagues_records(client, H, users):
    other, me = users["admin"].id, users["employee"].id
    for path in (f"/performance/users/{other}", f"/xp/users/{other}", f"/skills/users/{other}", f"/skills/assessments/{other}",
                 f"/training/users/{other}", f"/users/{other}/profile", f"/users/{other}/preferences"):
        assert client.get(path, headers=H["employee"]).status_code == 403, path
    for path in (f"/performance/users/{me}", f"/xp/users/{me}", f"/users/{me}/profile"):
        assert client.get(path, headers=H["employee"]).status_code == 200, path           # their own is fine
    assert client.put(f"/users/{other}/availability", headers=H["employee"], json={"availability": "available"}).status_code == 403
    assert client.put(f"/users/{me}/availability", headers=H["employee"], json={"availability": "on_leave"}).status_code == 403
    for path in (f"/performance/users/{other}", f"/xp/users/{other}", f"/skills/users/{other}"):
        assert client.get(path, headers=H["admin"]).status_code == 200, path               # managers may


def test_employee_cannot_run_manager_task_actions(client, H, users):
    from tests.test_integration import setup_factory, steps_of
    F = setup_factory(client, H, n_components=1, qty=5, sheets=10)
    tid = steps_of(client, H, F["comps"][0]["id"])["Designing"]["id"]
    assert client.post(f"/tasks/{tid}/assign", headers=H["employee"], json={"assignee_id": users["employee"].id}).status_code == 403
    assert client.post(f"/tasks/{tid}/cancel", headers=H["employee"], json={"reason": "just because"}).status_code == 403
    assert client.patch(f"/tasks/{tid}/schedule", headers=H["employee"], json={"delivery_date": "2030-01-01"}).status_code == 403
    assert client.post(f"/tasks/{tid}/cancel", headers=H["admin"], json={"reason": "duplicate task"}).status_code == 200


def test_employee_corrections_list_is_limited_to_their_own(client, H, users):
    assert client.get("/corrections", headers=H["employee"]).json() == []


# ---- the Owner configures what Admin may do
def test_owner_configures_admin_permissions_and_it_is_enforced_and_audited(client, H):
    from app.models import AuditLog
    roles = {r["name"]: r for r in client.get("/roles", headers=H["owner"]).json()}
    admin = roles["admin"]
    base = set(admin["permissions"])
    assert "orders.import" in base and "finance.read" not in base
    assert client.put(f"/roles/{admin['id']}/permissions", headers=H["admin"], json={"permissions": []}).status_code == 403      # admin cannot edit roles
    assert client.put(f"/roles/{admin['id']}/permissions", headers=H["employee"], json={"permissions": []}).status_code == 403
    assert client.put(f"/roles/{roles['owner']['id']}/permissions", headers=H["owner"], json={"permissions": []}).status_code == 409   # owner keeps all
    assert client.put(f"/roles/{admin['id']}/permissions", headers=H["owner"], json={"permissions": ["nope.nothing"]}).status_code == 422
    assert client.get("/permissions", headers=H["admin"]).status_code == 403
    # take one permission away: it is enforced on the very next backend call
    assert client.get("/orders", headers=H["admin"]).status_code == 200
    trimmed = sorted(base - {"orders.import"})
    r = client.put(f"/roles/{admin['id']}/permissions", headers=H["owner"], json={"permissions": trimmed})
    assert r.status_code == 200
    imp = [(m, p) for m, p, a, c in ROUTES if "orders.import" in c]
    assert imp and all(client.request(m, _concrete(p), headers=H["admin"], json={}).status_code == 403 for m, p in imp)
    with SessionLocal() as db:
        a = db.scalars(select(AuditLog).where(AuditLog.action == "role.permissions").order_by(AuditLog.id.desc())).first()
        assert a.detail["role"] == "admin" and a.detail["removed"] == ["orders.import"] and a.detail["added"] == []
    # put it back
    assert client.put(f"/roles/{admin['id']}/permissions", headers=H["owner"], json={"permissions": sorted(base)}).status_code == 200
    assert all(client.request(m, _concrete(p), headers=H["admin"], json={}).status_code != 403 for m, p in imp)
