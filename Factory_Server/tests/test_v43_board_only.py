"""v4.3 Board-only order control, enforced by the BACKEND: an employee token can never create or modify an order, sub-order,
part, workflow or import - only task-level production actions (stage update, inspection, claim) stay open to them."""
import re
from tests.test_v31_order_flow import F, mk_order  # noqa: F401

TASK_LEVEL = {"/components/{cid}/inspections", "/orders/{oid}/stages/{process_id}/update", "/orders/{oid}/claim"}


def test_employee_cannot_modify_orders_on_any_route(client, H, F):
    o, s, comps = mk_order(client, H, F)
    spec = client.get("/openapi.json").json()
    emp = F["w"]["nester_a"][1]
    checked = []
    for path, ops in spec["paths"].items():
        if not re.match(r"^/(orders|suborders|components|import|excel)", path) or path in TASK_LEVEL:
            continue
        for m in ("post", "put", "patch", "delete"):
            if m in ops:
                url = re.sub(r"\{[^}]+\}", "1", path)
                r = client.request(m.upper(), url, headers=emp, json={})
                assert r.status_code == 403, (m.upper(), path, r.status_code)
                checked.append((m, path))
    assert len(checked) >= 20                                       # guard: the sweep really covered the order API


def test_unauthenticated_and_order_state_unchanged(client, H, F):
    o, s, comps = mk_order(client, H, F)
    assert client.patch(f"/orders/{o['id']}", json={"priority": 1}).status_code == 401
    emp = F["w"]["nester_a"][1]
    client.patch(f"/orders/{o['id']}", headers=emp, json={"priority": 1, "status": "cancelled"})
    after = client.get(f"/orders/{o['id']}", headers=H["admin"]).json()
    assert after["priority"] == 4 and after["status"] != "cancelled"


def test_task_updates_remain_available_to_employees(client, H, F):
    from tests.test_v31_order_flow import upd
    o, s, comps = mk_order(client, H, F)
    nid, nh = F["w"]["nester_a"]
    assert upd(client, nh, o["id"], F["procs"]["Nesting"], "start").status_code == 200       # production work is NOT order editing
