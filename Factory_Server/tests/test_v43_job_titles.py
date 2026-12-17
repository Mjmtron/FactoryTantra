"""v4.3 job-title / department safety: nothing that people or history depend on is destroyed."""
from sqlalchemy import select
from app.models import EmployeeJobTitle, User
from tests.conftest import login
from tests.test_v31_order_flow import F, mk_user  # noqa: F401


def test_job_title_deletion_check_and_blocks(client, H, db):
    t = client.post("/job-titles", headers=H["admin"], json={"name": "Inspector", "process_ids": []}).json()
    chk = client.get(f"/job-titles/{t['id']}/deletion-check", headers=H["admin"]).json()
    assert chk["can_delete"] is True and chk["employees"] == 0
    uid, uh = mk_user(client, H, "insp1", t["id"])
    chk = client.get(f"/job-titles/{t['id']}/deletion-check", headers=H["admin"]).json()
    assert chk["can_delete"] is False and chk["employees"] == 1 and "Deactivate" in chk["alternative"]
    assert client.delete(f"/job-titles/{t['id']}", headers=H["admin"]).status_code == 409
    # secondary titles also block deletion
    t2 = client.post("/job-titles", headers=H["admin"], json={"name": "Trainer", "process_ids": []}).json()
    db.add(EmployeeJobTitle(user_id=uid, job_title_id=t2["id"]))
    db.commit()
    assert client.get(f"/job-titles/{t2['id']}/deletion-check", headers=H["admin"]).json()["additional_titles"] == 1
    assert client.delete(f"/job-titles/{t2['id']}", headers=H["admin"]).status_code == 409
    # deactivating is allowed and keeps the person's title
    assert client.patch(f"/job-titles/{t['id']}", headers=H["admin"], json={"is_active": False}).status_code == 200
    me = [u for u in client.get("/users", headers=H["admin"]).json() if u["id"] == uid][0]
    assert me["job_title"] == "Inspector"
    assert client.get(f"/job-titles/{t['id']}/deletion-check", headers=uh).status_code == 403          # employees cannot manage titles
    assert client.delete(f"/job-titles/{t['id']}", headers=uh).status_code == 403


def test_department_with_people_cannot_be_deleted_but_can_be_deactivated(client, H):
    d = client.post("/departments", headers=H["admin"], json={"name": "Finishing"}).json()
    uid, _ = mk_user(client, H, "fin1")
    client.patch(f"/users/{uid}", headers=H["admin"], json={"department_id": d["id"]})
    r = client.delete(f"/departments/{d['id']}", headers=H["admin"])
    assert r.status_code == 409 and r.json()["detail"]["code"] == "department_has_employees"
    assert client.patch(f"/departments/{d['id']}", headers=H["admin"], json={"is_active": False}).status_code == 200
    u = [x for x in client.get("/users", headers=H["admin"]).json() if x["id"] == uid][0]
    assert u["department"] == "Finishing"                                    # the employee keeps the department record
    d2 = client.post("/departments", headers=H["admin"], json={"name": "Assembly"}).json()
    r = client.delete(f"/departments/{d['id']}", params={"reassign_to": d2["id"]}, headers=H["admin"])
    assert r.status_code == 200 and r.json()["reassigned"]["employees_moved"] == 1                      # people move, none lost
    u = [x for x in client.get("/users", headers=H["admin"]).json() if x["id"] == uid][0]
    assert u["department"] == "Assembly"
