from tests.conftest import login, make_user


def test_login_and_me(client, users):
    h = login(client, "owner")
    me = client.get("/auth/me", headers=h).json()
    assert me["role"] == "owner" and "system.configure" in me["permissions"]


def test_wrong_password_generic_error(client, users):
    r1 = client.post("/auth/login", json={"username": "owner", "password": "nope-nope"})
    r2 = client.post("/auth/login", json={"username": "ghost", "password": "nope-nope"})
    assert r1.status_code == r2.status_code == 401 and r1.json() == r2.json()  # no account enumeration


def test_lockout_after_repeated_failures(client, users):
    for _ in range(5):
        assert client.post("/auth/login", json={"username": "employee", "password": "bad-bad-bad"}).status_code == 401
    r = client.post("/auth/login", json={"username": "employee", "password": "Passw0rd!x"})
    assert r.status_code == 423  # even the right password is refused while locked


def test_no_token_rejected(client, users):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_refresh_and_logout_revokes(client, users):
    tok = client.post("/auth/login", json={"username": "admin", "password": "Passw0rd!x"}).json()
    new = client.post("/auth/refresh", json={"refresh_token": tok["refresh_token"]})
    assert new.status_code == 200
    # an access token is not accepted as a refresh token
    assert client.post("/auth/refresh", json={"refresh_token": tok["access_token"]}).status_code == 401
    h = {"Authorization": f"Bearer {tok['access_token']}"}
    assert client.post("/auth/logout", headers=h).status_code == 204
    assert client.get("/auth/me", headers=h).status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token": tok["refresh_token"]}).status_code == 401


def test_deactivate_kills_live_session_immediately(client, users, H):
    assert client.get("/auth/me", headers=H["employee"]).status_code == 200
    r = client.post(f"/users/{users['employee'].id}/deactivate", headers=H["owner"])
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert client.get("/auth/me", headers=H["employee"]).status_code == 401
    assert client.post("/auth/login", json={"username": "employee", "password": "Passw0rd!x"}).status_code == 401


def test_deactivation_rights_and_not_self(client, users, H):
    # owner AND administrator may deactivate employees; employees may not (and never anyone above them)
    assert client.post(f"/users/{users['admin'].id}/deactivate", headers=H["employee"]).status_code == 403
    assert client.post(f"/users/{users['owner'].id}/deactivate", headers=H["admin"]).status_code == 403
    assert client.post(f"/users/{users['employee'].id}/deactivate", headers=H["admin"]).status_code == 200
    assert client.post(f"/users/{users['owner'].id}/deactivate", headers=H["owner"]).status_code == 409     # not yourself
    assert client.post(f"/users/{users['owner'].id}/deactivate", headers=H["admin"]).status_code == 403     # rank rule: never the owner


def test_rbac_worker_cannot_manage_users(client, users, H):
    body = {"username": "newguy", "password": "Passw0rd!x", "full_name": "New", "role": "employee"}
    assert client.post("/users", json=body, headers=H["employee"]).status_code == 403
    assert client.get("/users", headers=H["employee"]).status_code == 403
    assert client.post("/users", json=body, headers=H["admin"]).status_code == 201


def test_admin_cannot_create_owner_or_peer(client, users, H):
    body = {"username": "evil", "password": "Passw0rd!x", "full_name": "E", "role": "owner"}
    assert client.post("/users", json=body, headers=H["admin"]).status_code == 403
    body["role"] = "admin"
    assert client.post("/users", json=body, headers=H["admin"]).status_code == 403


def test_password_not_stored_plain(db, users):
    from sqlalchemy import select
    from app.models import User
    u = db.scalar(select(User).where(User.username == "owner"))
    assert "Passw0rd" not in u.password_hash and u.password_hash.startswith("$2")


def test_change_password_flow(client, users, H):
    r = client.post("/auth/change-password", headers=H["employee"],
                    json={"old_password": "wrong-one", "new_password": "NewPassw0rd!"})
    assert r.status_code == 400
    r = client.post("/auth/change-password", headers=H["employee"],
                    json={"old_password": "Passw0rd!x", "new_password": "NewPassw0rd!"})
    assert r.status_code == 204
    assert client.post("/auth/login", json={"username": "employee", "password": "NewPassw0rd!"}).status_code == 200


def test_owner_can_edit_role_permissions_but_not_owner_role(client, users, H):
    roles = {r["name"]: r for r in client.get("/roles", headers=H["owner"]).json()}
    r = client.put(f"/roles/{roles['employee']['id']}/permissions", headers=H["owner"],
                   json={"permissions": ["orders.read"]})
    assert r.status_code == 200
    h = login(client, "employee")  # fresh login sees new grants
    assert client.get("/auth/me", headers=h).json()["permissions"] == ["orders.read"]
    assert client.put(f"/roles/{roles['owner']['id']}/permissions", headers=H["owner"],
                      json={"permissions": []}).status_code == 409


def test_reset_password_script_unlocks_and_revokes_sessions(client, users, H):
    from scripts.reset_password import reset
    for _ in range(5):
        client.post("/auth/login", json={"username": "employee", "password": "bad-bad-bad"})
    assert client.post("/auth/login", json={"username": "employee", "password": "Passw0rd!x"}).status_code == 423
    reset("employee", "Brand#New1234")
    assert client.get("/auth/me", headers=H["employee"]).status_code == 401           # old sessions ended
    r = client.post("/auth/login", json={"username": "employee", "password": "Brand#New1234"})
    assert r.status_code == 200 and r.json()["must_change_password"] is True       # unlocked, must change it
