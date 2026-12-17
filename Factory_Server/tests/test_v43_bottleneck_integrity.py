"""v4.3 data-integrity guard: removed (soft-deleted) and cancelled orders must NEVER contribute to the operational
production-bottleneck analysis (neither the desktop report nor the owner console), whatever route removed them."""
from datetime import date, timedelta
import pytest
from tests.test_integration import mk_worker, setup_factory, steps_of
from tests.test_production import F, W, assign, prog, ready_designing  # noqa: F401
from tests.test_owner_console import spread_logs


def report_rows(client, H):
    rep = client.get("/reports/bottlenecks", headers=H["admin"]).json()
    return {r[0]: r for r in rep["rows"]}


def owner_rows(client, H):
    return {p["process"]: p for p in client.get("/owner/bottlenecks", headers=H["owner"]).json()["processes"]}


def second_order(client, H, F):
    """A second, valid, active order using the same stock/material (so it must keep counting)."""
    o = client.post("/orders", headers=H["owner"], json={"order_number": "2002", "company_id": F["company"]["id"], "priority": 1,
                                                          "expected_delivery": str(date.today() + timedelta(days=10))}).json()
    sub = client.post(f"/orders/{o['id']}/suborders", headers=H["owner"], json={"suborder_number": "2002-A"}).json()
    for i in (1, 2):
        r = client.post(f"/suborders/{sub['id']}/components", headers=H["owner"], json={
            "name": f"Valid {i}", "drawing_number": f"V-{i:03d}", "material_id": F["mat"]["id"], "thickness_mm": "3",
            "length_mm": "1000", "width_mm": "500", "required_qty": 7})
        assert r.status_code == 201, r.text
    return o


def test_cancelled_order_is_not_an_operational_bottleneck(client, H, F):
    base = report_rows(client, H)["Designing"]
    assert base[1] == 3 and base[2] == 30                          # F: 3 parts x 10 pieces
    assert client.patch(f"/orders/{F['order']['id']}", headers=H["admin"], json={"status": "cancelled"}).status_code == 200
    assert "Designing" not in report_rows(client, H)               # nothing active left -> stage disappears
    assert "Designing" not in owner_rows(client, H) or owner_rows(client, H)["Designing"]["pending_pieces"] == 0


def test_removed_order_with_history_is_excluded_everywhere(client, H, F, W, db):
    other = second_order(client, H, F)
    d, ah = ready_designing(client, H, F, W)
    for _ in range(4):
        assert prog(client, ah, d, completed=1).status_code == 200
    spread_logs(db)
    before_owner = owner_rows(client, H)["Designing"]
    assert before_owner["pending_pieces"] == 26 + 14 and before_owner["pieces_per_day"] == 1.0   # 30-4 pending + 14 of the valid order
    assert client.patch(f"/orders/{F['order']['id']}", headers=H["admin"], json={"status": "cancelled"}).status_code == 200
    r = client.delete(f"/orders/{F['order']['id']}", headers=H["admin"])
    assert r.status_code == 200 and r.json()["archived"] is True    # production history exists -> soft-delete (archived)
    rep = report_rows(client, H)["Designing"]
    assert rep[1] == 2 and rep[2] == 14                             # only the valid order's two parts / 14 pieces
    own = owner_rows(client, H)["Designing"]
    assert own["pending_pieces"] == 14 and own["open_steps"] == 2
    assert own["history_days"] == 0 and own["pieces_per_day"] is None   # throughput of a removed order is not operational capacity


def test_restoring_a_removed_order_brings_it_back(client, H, F, W):
    d, ah = ready_designing(client, H, F, W)
    assert prog(client, ah, d, completed=1).status_code == 200      # history exists -> removal archives instead of erasing
    assert client.patch(f"/orders/{F['order']['id']}", headers=H["admin"], json={"status": "cancelled"}).status_code == 200
    assert client.delete(f"/orders/{F['order']['id']}", headers=H["admin"]).json()["archived"] is True
    second_order(client, H, F)
    assert report_rows(client, H)["Designing"][1] == 2
    assert client.post(f"/orders/{F['order']['id']}/restore", headers=H["admin"]).status_code == 200
    assert client.patch(f"/orders/{F['order']['id']}", headers=H["admin"], json={"status": "open"}).status_code == 200
    assert report_rows(client, H)["Designing"][1] == 5


def test_completed_orders_are_not_open_work(client, H, F):
    assert client.patch(f"/orders/{F['order']['id']}", headers=H["admin"], json={"status": "completed"}).status_code == 200
    assert "Designing" not in report_rows(client, H)
