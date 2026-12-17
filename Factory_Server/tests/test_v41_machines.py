"""v4.1 machines: edit, status, faults, maintenance, history, retire - with permissions."""


def mk(client, H, name="Laser 1", cat="Laser", who="admin"):
    return client.post("/machines", headers=H[who], json={"name": name, "category": cat})


def test_machine_lifecycle(client, H):
    r = mk(client, H)
    assert r.status_code == 201
    mid = r.json()["id"]
    assert mk(client, H, "laser 1").status_code == 409                                       # names unique, case-insensitively
    dept = client.post("/departments", headers=H["admin"], json={"name": "Laser Bay M"}).json()["id"]
    r = client.patch(f"/machines/{mid}", headers=H["admin"], json={"name": "Laser 1 (6kW)", "category": "Fibre laser", "department_id": dept})
    assert r.status_code == 200 and r.json()["name"] == "Laser 1 (6kW)" and r.json()["department_id"] == dept
    assert client.patch(f"/machines/{mid}", headers=H["admin"], json={"clear_department": True}).json()["department_id"] is None
    mk(client, H, "Press 2", "Bending")
    assert client.patch(f"/machines/{mid}", headers=H["admin"], json={"name": "press 2"}).status_code == 409
    assert client.patch(f"/machines/{mid}", headers=H["admin"], json={"department_id": 99999}).status_code == 422
    assert client.patch(f"/machines/{mid}", headers=H["admin"], json={"name": "  "}).status_code == 422
    assert client.patch("/machines/99999", headers=H["admin"], json={"name": "x"}).status_code == 404
    assert client.patch(f"/machines/{mid}", headers=H["employee"], json={"name": "hacked"}).status_code == 403
    # status, fault report (employees may report), maintenance, history
    assert client.post(f"/machines/{mid}/status", headers=H["admin"], json={"status": "maintenance", "reason": "lens clean"}).status_code in (200, 201)
    assert client.post(f"/machines/{mid}/report-fault", headers=H["employee"], json={"reason": "beam off-centre"}).status_code in (200, 201)
    assert [m for m in client.get("/machines", headers=H["admin"]).json() if m["id"] == mid][0]["status"] == "faulty"
    assert client.post(f"/machines/{mid}/maintenance", headers=H["admin"], json={"description": "replaced nozzle"}).status_code in (200, 201)
    assert client.post(f"/machines/{mid}/status", headers=H["admin"], json={"status": "bogus"}).status_code == 422
    assert client.post(f"/machines/{mid}/status", headers=H["admin"], json={"status": "operational"}).status_code in (200, 201)
    h = client.get(f"/machines/{mid}/history", headers=H["admin"]).json()
    assert [x["description"] for x in h["maintenance"]] == ["replaced nozzle"] and len(h["downtime"]) >= 1
    assert client.delete(f"/machines/{mid}", headers=H["employee"]).status_code == 403
    assert client.delete(f"/machines/{mid}", headers=H["admin"]).status_code in (200, 204)
    assert mid not in [m["id"] for m in client.get("/machines", headers=H["admin"]).json()]
