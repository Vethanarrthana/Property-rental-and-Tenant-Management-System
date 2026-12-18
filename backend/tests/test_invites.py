from datetime import timedelta

from app.extensions import db
from app.models import Tenant, utcnow
from .conftest import PASSWORD, auth_headers, login, make_user
from .test_tenancies import do_move_in, mk_property, mk_tenant, move_in_body


def invite_token(client, headers, tenant_id):
    r = client.post(f"/api/tenants/{tenant_id}/invite", headers=headers)
    assert r.status_code == 200, r.get_json()
    return r.get_json()["invite_url"].split("token=")[1]


def test_invite_preview_accept_and_single_use(client, owner_a):
    t = mk_tenant(client, owner_a)
    token = invite_token(client, owner_a, t["id"])
    pv = client.get(f"/api/invites/{token}").get_json()
    assert pv == {"tenant_name": "Ravi Kumar", "owner_name": "A"}
    r = client.post("/api/invites/accept", json={"token": token, "email": "Ravi@Example.com", "password": "Tenant1234"})
    assert r.status_code == 201
    body = r.get_json()
    assert body["user"]["role"] == "tenant" and body["user"]["email"] == "ravi@example.com"
    # link is single-use and the tenant record is now linked to the account
    assert client.get(f"/api/invites/{token}").status_code == 404
    assert client.post("/api/invites/accept", json={"token": token, "email": "x@example.com", "password": "Tenant1234"}).status_code == 404
    detail = client.get(f"/api/tenants/{t['id']}", headers=owner_a).get_json()["tenant"]
    assert detail["has_account"] is True and detail["invite_pending"] is False
    assert client.post(f"/api/tenants/{t['id']}/invite", headers=owner_a).status_code == 409  # already joined


def test_invite_expiry_and_garbage_tokens(app, client, owner_a):
    t = mk_tenant(client, owner_a)
    token = invite_token(client, owner_a, t["id"])
    assert client.get("/api/invites/not-a-real-token").status_code == 404
    with app.app_context():
        row = db.session.get(Tenant, t["id"])
        row.invite_expires_at = utcnow() - timedelta(minutes=1)
        db.session.commit()
    assert client.get(f"/api/invites/{token}").status_code == 404


def test_reinviting_invalidates_the_old_link(client, owner_a):
    t = mk_tenant(client, owner_a)
    first = invite_token(client, owner_a, t["id"])
    second = invite_token(client, owner_a, t["id"])
    assert client.get(f"/api/invites/{first}").status_code == 404
    assert client.get(f"/api/invites/{second}").status_code == 200


def test_invite_with_existing_email_asks_to_sign_in(app, client, owner_a):
    make_user(app, "taken@example.com", role="tenant")
    t = mk_tenant(client, owner_a)
    token = invite_token(client, owner_a, t["id"])
    r = client.post("/api/invites/accept", json={"token": token, "email": "taken@example.com", "password": "Tenant1234"})
    assert r.status_code == 409
    # the existing tenant account can claim the link instead
    th = auth_headers(client, "taken@example.com")
    assert client.post("/api/invites/claim", headers=th, json={"token": token}).status_code == 200
    assert client.post("/api/invites/claim", headers=th, json={"token": token}).status_code == 404


def test_owner_cannot_use_claim(client, owner_a, owner_b):
    t = mk_tenant(client, owner_a)
    token = invite_token(client, owner_a, t["id"])
    assert client.post("/api/invites/claim", headers=owner_b, json={"token": token}).status_code == 403


def test_tenant_portal_shows_only_own_tenancies(client, owner_a, owner_b):
    # owner A has tenant Ravi (with an account) in a unit; owner B has a different tenant
    pa = mk_property(client, owner_a)
    ta = mk_tenant(client, owner_a)
    pb = mk_property(client, owner_b, name="B Villa")
    tb = mk_tenant(client, owner_b, name="Other Person", phone="9222222222")
    for h, p, t in ((owner_a, pa, ta), (owner_b, pb, tb)):
        assert client.post("/api/tenancies", headers=h, json=move_in_body(p["units"][0]["id"], t["id"])).status_code == 201
    token = invite_token(client, owner_a, ta["id"])
    reg = client.post("/api/invites/accept", json={"token": token, "email": "ravi@example.com", "password": "Tenant1234"}).get_json()
    th = {"Authorization": f"Bearer {reg['access_token']}"}
    items = client.get("/api/portal/tenancies", headers=th).get_json()["items"]
    assert len(items) == 1
    assert items[0]["unit"]["property_name"] == "Green Villa"
    assert items[0]["owner"]["name"] == "A" and items[0]["agreement"]["monthly_rent"] == "12000.00"
    assert "tenant" not in items[0]  # no other tenant data is exposed
    # a tenant cannot use any owner endpoint
    for url in ("/api/properties", "/api/tenants", "/api/tenancies", "/api/agreements"):
        assert client.get(url, headers=th).status_code == 403
    # and owners have no access to the portal
    assert client.get("/api/portal/tenancies", headers=owner_a).status_code == 403
