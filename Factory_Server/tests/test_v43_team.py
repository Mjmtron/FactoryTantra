"""v4.3 team directory."""
from sqlalchemy import select
from app.models import User
from tests.conftest import login, make_user
from tests.test_v31_order_flow import F  # noqa: F401


def flat(j):
    return {m["name"]: m for g in j["departments"] for m in g["members"]}


def test_directory_shows_team_without_confidential_fields(client, H, F, db):
    d = client.post("/departments", headers=H["admin"], json={"name": "Laser Bay"}).json()
    lid, lh = F["w"]["laser_b"]
    client.patch(f"/users/{lid}", headers=H["admin"], json={"department_id": d["id"]})
    nh = F["w"]["nester_a"][1]
    j = client.get("/team/directory", headers=nh).json()
    m = flat(j)
    assert {"Laser_B", "Nester_A", "Nester_B", "Bender_C"} <= set(m)
    lb = m["Laser_B"]
    assert lb["department"] == "Laser Bay" and lb["job_title"] == "Laser Cutting operator" and lb["role"] == "Employee"
    assert lb["operations"] == ["Laser Cutting"] and lb["status"] == "available" and lb["initials"] == "L"
    blob = str(j).lower()
    for secret in ("password", "phone", "username", "xp", "permission", "salary", "profit"):
        assert secret not in blob, secret
    assert m["Nester_A"]["is_me"] is True
    assert j["departments"][0]["members"][0]["is_me"] is True or j["my_department_id"] != j["departments"][0]["department_id"]


def test_directory_filters_and_collaborators_and_status(client, H, F):
    nh = F["w"]["nester_a"][1]
    lid, lh = F["w"]["laser_b"]
    laser = F["procs"]["Laser Cutting"]
    only = flat(client.get("/team/directory", headers=nh, params={"process_id": laser}).json())
    assert set(only) == {"Laser_B"}                                                  # who can collaborate on a laser task
    assert set(flat(client.get("/team/directory", headers=nh, params={"q": "bend"}).json())) == {"Bender_C"}
    client.put(f"/users/{lid}/availability", headers=H["admin"], json={"availability": "on_leave"})
    assert flat(client.get("/team/directory", headers=nh).json())["Laser_B"]["status"] == "on_leave"
    assert client.get("/team/directory").status_code == 401


def test_owner_and_developer_visibility(client, H, F, db):
    nh = F["w"]["nester_a"][1]
    make_user(db, "devx", "developer", full_name="Dev X")
    names = flat(client.get("/team/directory", headers=nh).json())
    assert "Dev X" not in names and not any(n.lower().startswith("owner") for n in names)   # technical / non-floor accounts stay out
    d = client.post("/departments", headers=H["owner"], json={"name": "Management"}).json()
    owner = db.scalar(select(User).where(User.username == "owner"))
    assert client.patch(f"/users/{owner.id}", headers=H["owner"], json={"department_id": d["id"]}).status_code == 200
    j = client.get("/team/directory", headers=nh).json()
    assert [g for g in j["departments"] if g["department"] == "Management"]                # owner with a department is listed
