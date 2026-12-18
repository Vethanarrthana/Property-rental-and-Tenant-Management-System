from .conftest import PASSWORD, auth_headers, login, make_user

REG = {"email": "New@Example.com", "password": "Sturdy123", "full_name": "New Owner", "phone": "9876500000"}


def test_register_creates_owner_and_lowercases_email(client):
    r = client.post("/api/auth/register", json=REG)
    assert r.status_code == 201
    body = r.get_json()
    assert body["user"]["email"] == "new@example.com"
    assert body["user"]["role"] == "owner"
    assert "password" not in str(body).lower().replace("password_hash", "")  # no hash leaked
    assert "password_hash" not in body["user"]


def test_register_cannot_choose_admin_role(client):
    r = client.post("/api/auth/register", json={**REG, "role": "admin"})
    assert r.status_code == 422  # unknown field rejected, not silently accepted


def test_register_duplicate_email(client):
    client.post("/api/auth/register", json=REG)
    r = client.post("/api/auth/register", json={**REG, "email": "new@example.com"})
    assert r.status_code == 409


def test_register_rejects_weak_password(client):
    for pw in ("short1", "allletters", "12345678"):
        r = client.post("/api/auth/register", json={**REG, "password": pw})
        assert r.status_code == 422, pw
        assert "password" in r.get_json()["error"]["fields"]


def test_login_success_and_failure(app, client):
    make_user(app, "o@example.com")
    assert login(client, "o@example.com").status_code == 200
    bad = login(client, "o@example.com", "wrong-pass1")
    assert bad.status_code == 401
    unknown = login(client, "nobody@example.com")
    assert unknown.status_code == 401
    # same message for unknown email and wrong password
    assert bad.get_json()["error"]["message"] == unknown.get_json()["error"]["message"]


def test_inactive_account_cannot_login(app, client):
    make_user(app, "off@example.com", active=False)
    assert login(client, "off@example.com").status_code == 403


def test_protected_route_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/properties").status_code == 401


def test_me_and_profile_update(app, client):
    make_user(app, "o@example.com")
    h = auth_headers(client, "o@example.com")
    assert client.get("/api/auth/me", headers=h).get_json()["user"]["email"] == "o@example.com"
    r = client.patch("/api/auth/me", headers=h, json={"full_name": "Renamed Owner"})
    assert r.get_json()["user"]["full_name"] == "Renamed Owner"
    # role/email cannot be changed through the profile endpoint
    assert client.patch("/api/auth/me", headers=h, json={"role": "admin"}).status_code == 422
    assert client.patch("/api/auth/me", headers=h, json={"email": "x@y.com"}).status_code == 422


def test_refresh_token_cannot_be_used_as_access_token(app, client):
    make_user(app, "o@example.com")
    tokens = login(client, "o@example.com").get_json()
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tokens['refresh_token']}"})
    assert r.status_code == 422 or r.status_code == 401
    ok = client.post("/api/auth/refresh", headers={"Authorization": f"Bearer {tokens['refresh_token']}"})
    assert ok.status_code == 200 and "access_token" in ok.get_json()


def test_change_password_revokes_old_tokens(app, client):
    make_user(app, "o@example.com")
    old = auth_headers(client, "o@example.com")
    r = client.post("/api/auth/change-password", headers=old,
                    json={"current_password": PASSWORD, "new_password": "BrandNew123"})
    assert r.status_code == 200
    assert client.get("/api/auth/me", headers=old).status_code == 401  # old session ended
    new = {"Authorization": f"Bearer {r.get_json()['access_token']}"}
    assert client.get("/api/auth/me", headers=new).status_code == 200
    assert login(client, "o@example.com", "BrandNew123").status_code == 200


def test_change_password_requires_correct_current(app, client):
    make_user(app, "o@example.com")
    h = auth_headers(client, "o@example.com")
    r = client.post("/api/auth/change-password", headers=h,
                    json={"current_password": "nope-nope1", "new_password": "BrandNew123"})
    assert r.status_code == 422


def test_logout_all_devices_revokes_tokens(app, client):
    make_user(app, "o@example.com")
    h = auth_headers(client, "o@example.com")
    assert client.post("/api/auth/logout", headers=h, json={"all_devices": True}).status_code == 204
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_forgot_and_reset_password_flow(app, client, monkeypatch):
    sent = {}
    monkeypatch.setattr("app.routes.auth.send_email", lambda to, subject, body: sent.update(to=to, body=body))
    make_user(app, "o@example.com")
    # unknown email gives the same response and sends nothing
    r1 = client.post("/api/auth/forgot-password", json={"email": "ghost@example.com"})
    assert r1.status_code == 200 and not sent
    r2 = client.post("/api/auth/forgot-password", json={"email": "o@example.com"})
    assert r2.status_code == 200 and r1.get_json() == r2.get_json()
    token = sent["body"].split("token=")[1].split()[0]
    assert client.post("/api/auth/reset-password", json={"token": token, "password": "Reset12345"}).status_code == 200
    assert login(client, "o@example.com", "Reset12345").status_code == 200
    # link is single-use
    assert client.post("/api/auth/reset-password", json={"token": token, "password": "Another1234"}).status_code == 400
    assert client.post("/api/auth/reset-password", json={"token": "garbage", "password": "Another1234"}).status_code == 400


def test_roles_are_enforced(app, client):
    make_user(app, "t@example.com", role="tenant")
    make_user(app, "o@example.com", role="owner")
    th = auth_headers(client, "t@example.com")
    oh = auth_headers(client, "o@example.com")
    assert client.get("/api/properties", headers=th).status_code == 403
    assert client.get("/api/admin/users", headers=oh).status_code == 403


def test_admin_can_deactivate_user_and_sessions_end(app, client):
    make_user(app, "admin@example.com", role="admin")
    oid = make_user(app, "o@example.com")
    ah = auth_headers(client, "admin@example.com")
    oh = auth_headers(client, "o@example.com")
    assert client.patch(f"/api/admin/users/{oid}", headers=ah, json={"is_active": False}).status_code == 200
    assert client.get("/api/auth/me", headers=oh).status_code == 401
    assert login(client, "o@example.com").status_code == 403
    # admin cannot lock themselves out
    me = client.get("/api/auth/me", headers=ah).get_json()["user"]["id"]
    assert client.patch(f"/api/admin/users/{me}", headers=ah, json={"is_active": False}).status_code == 409
