"""v4.1 fixes: partial audit search, QR label duplicate-policy contract (what the desktop now sends), QC routes reachable."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import text, func, select
from app.core.db import SessionLocal
from app.models import AuditLog, User
from tests.test_v31_order_flow import F, mk_order  # noqa: F401  (F is a fixture)


def _seed(users):
    with SessionLocal() as s:
        s.execute(text("select set_config('tantra.allow_audit_purge', 'on', true)"))      # v4.3: audit_logs is append-only; only a purge flag lets TEST set-up clear it
        s.execute(AuditLog.__table__.delete())      # TEST database only: drop the rows the login fixtures wrote, so counts are exact
        uid = users["owner"].id
        for action, entity, eid, detail in (
            ("drawings.scan", "drawing_folder", "1", {"label": "Reference drawings"}),
            ("drawings.alias_add", "drawing_alias", "7", {"alias": "ABC Ind."}),
            ("user.deactivate", "user", "2", {}),
            ("login", "user", "1", {}),
            ("order.update", "order", "123", {"note": "100% done"}),
        ):
            s.add(AuditLog(user_id=uid, action=action, entity=entity, entity_id=eid, detail=detail))
        s.commit()


def search(client, H, **q):
    r = client.get("/audit/search", headers=H["owner"], params=q)
    assert r.status_code == 200, r.text
    return r.json()


def test_partial_case_insensitive_search(client, H, users):
    _seed(users)
    assert {i["action"] for i in search(client, H, q="drawing")["items"]} == {"drawings.scan", "drawings.alias_add"}   # the bug: 'drawing' found nothing
    assert search(client, H, q="DRAWING")["total"] == 2                       # case-insensitive
    assert search(client, H, q="alias")["total"] == 1                         # action substring
    assert search(client, H, q="drawing_fold")["total"] == 1                  # entity substring
    assert search(client, H, q="123")["total"] == 1                           # entity id
    assert search(client, H, q="Owner")["total"] == 5                         # employee name / username
    assert search(client, H, q="abc ind")["total"] == 1                       # inside the detail JSON
    assert search(client, H, q="drawings alias")["total"] == 1                # every word must match (AND)
    assert search(client, H, q="zzz-nothing")["total"] == 0


def test_wildcards_are_literal(client, H, users):
    _seed(users)
    assert search(client, H, q="%")["total"] == 1       # only the '100% done' row; '%' is not "match everything"
    assert search(client, H, q="_")["total"] == 2       # only the 2 rows that really contain an underscore (unescaped, _ would match all 5)


def test_filters_and_pagination(client, H, users):
    _seed(users)
    assert search(client, H, category="drawings")["total"] == 2
    assert search(client, H, category="login")["total"] == 1
    assert search(client, H, category="draw")["total"] == 0                    # a category is a whole prefix, not a substring
    assert search(client, H, user_id=users["owner"].id)["total"] == 5
    assert search(client, H, user_id=users["admin"].id)["total"] == 0
    today = datetime.now(timezone.utc).date()
    assert search(client, H, date_from=str(today))["total"] == 5
    assert search(client, H, date_from=str(today + timedelta(days=1)))["total"] == 0
    assert search(client, H, date_to=str(today))["total"] == 5                 # 'to' is inclusive of the whole day
    assert search(client, H, date_to=str(today - timedelta(days=1)))["total"] == 0
    p1 = search(client, H, q="drawing", limit=1, offset=0); p2 = search(client, H, q="drawing", limit=1, offset=1)
    assert p1["total"] == p2["total"] == 2 and len(p1["items"]) == len(p2["items"]) == 1 and p1["items"][0]["id"] != p2["items"][0]["id"]
    assert {i["user"] for i in p1["items"]} == {"Owner"}
    assert "drawings" in client.get("/audit/categories", headers=H["owner"]).json()


def test_audit_search_is_owner_only_and_read_only(client, H, users):
    _seed(users)
    for role in ("admin", "employee"):
        assert client.get("/audit/search", headers=H[role], params={"q": "x"}).status_code == 403
        assert client.get("/audit/categories", headers=H[role]).status_code == 403
    assert client.get("/audit/search").status_code == 401
    with SessionLocal() as s:
        before = s.scalar(select(func.count()).select_from(AuditLog))
    search(client, H, q="drawing")
    with SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(AuditLog)) == before
    assert client.get("/audit", headers=H["owner"], params={"action": "login"}).json()[0]["action"] == "login"   # old endpoint unchanged


def test_label_policy_contract(client, H, F):
    o, s, comps = mk_order(client, H, F, qtys=(5, 6), bending=(False, False), drawings=["DUP1", "DUP1"])
    url = f"/orders/{o['id']}/labels/pdf"
    bad = client.post(url, headers=H["admin"], json={"duplicate_policy": "skip"})
    assert bad.status_code == 422 and "duplicate_policy" in bad.json()["detail"]           # the old desktop value stays invalid
    ask = client.post(url, headers=H["admin"], json={"duplicate_policy": "ask"})
    d = ask.json()["detail"]
    assert ask.status_code == 409 and d["code"] == "duplicate_drawing_numbers" and len(d["duplicates"][0]["parts"]) == 2
    sep = client.post(url, headers=H["admin"], json={"duplicate_policy": "separate"})
    assert sep.status_code == 200 and sep.headers["X-Label-Count"] == "2" and sep.content.startswith(b"%PDF")


def test_quality_routes_exist_and_are_permissioned(client, H):
    for path in ("/rework", "/corrections", "/anomalies"):
        assert client.get(path, headers=H["owner"]).status_code == 200, path
    assert client.get("/anomalies", headers=H["employee"]).status_code == 403
    assert client.get("/rework", headers=H["employee"]).status_code in (200, 403)
