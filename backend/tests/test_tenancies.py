from datetime import date, timedelta

import pytest

from app import utils
from app.extensions import db
from app.models import DepositTransaction
from .conftest import PROPERTY, auth_headers, make_user

TODAY = date(2026, 11, 15)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(utils, "today_ist", lambda: TODAY)


def mk_property(client, h, **kw):
    r = client.post("/api/properties", headers=h, json={**PROPERTY, **kw})
    assert r.status_code == 201, r.get_json()
    return r.get_json()["property"]


def mk_tenant(client, h, name="Ravi Kumar", phone="9000000001", **kw):
    r = client.post("/api/tenants", headers=h, json={"full_name": name, "phone": phone, **kw})
    assert r.status_code == 201, r.get_json()
    return r.get_json()["tenant"]


def move_in_body(unit_id, tenant_id, **kw):
    body = {"unit_id": unit_id, "tenant_id": tenant_id, "move_in_date": "2026-11-01",
            "agreement": {"end_date": "2027-10-31", "monthly_rent": "12000", "security_deposit": "60000",
                          "escalation_percent": "5", "late_fee_per_day": "50", "grace_days": 3},
            "deposit_received": "60000"}
    body.update(kw)
    return body


@pytest.fixture()
def setup(client, owner_a):
    p = mk_property(client, owner_a)
    t = mk_tenant(client, owner_a)
    return {"h": owner_a, "unit": p["units"][0]["id"], "property": p["id"], "tenant": t["id"]}


def do_move_in(client, s, **kw):
    return client.post("/api/tenancies", headers=s["h"], json=move_in_body(s["unit"], s["tenant"], **kw))


# ---- tenants -----------------------------------------------------------------
def test_tenant_crud_and_duplicate_phone(client, owner_a):
    t = mk_tenant(client, owner_a, email="")
    assert t["email"] is None and t["has_account"] is False
    dup = client.post("/api/tenants", headers=owner_a, json={"full_name": "Other", "phone": "9000000001"})
    assert dup.status_code == 422 and "phone" in dup.get_json()["error"]["fields"]
    r = client.patch(f"/api/tenants/{t['id']}", headers=owner_a, json={"full_name": "Ravi K"})
    assert r.get_json()["tenant"]["full_name"] == "Ravi K"
    assert client.post("/api/tenants", headers=owner_a, json={"full_name": "X", "phone": "abc"}).status_code == 422
    assert client.get("/api/tenants?search=ravi", headers=owner_a).get_json()["total"] == 1


def test_tenants_are_private_to_their_owner(client, owner_a, owner_b):
    t = mk_tenant(client, owner_a)
    assert client.get(f"/api/tenants/{t['id']}", headers=owner_b).status_code == 404
    assert client.patch(f"/api/tenants/{t['id']}", headers=owner_b, json={"full_name": "Hijack"}).status_code == 404
    assert client.post(f"/api/tenants/{t['id']}/invite", headers=owner_b).status_code == 404
    assert client.get("/api/tenants", headers=owner_b).get_json()["total"] == 0


# ---- move in -------------------------------------------------------------------
def test_move_in_creates_tenancy_agreement_deposit_and_occupies_unit(client, app, setup):
    r = do_move_in(client, setup)
    assert r.status_code == 201, r.get_json()
    ten = r.get_json()["tenancy"]
    assert ten["status"] == "active" and ten["deposit_received"] == "60000.00"
    ag = ten["agreements"][0]
    assert ag["start_date"] == "2026-11-01" and ag["status"] == "active"
    assert ag["monthly_rent"] == "12000.00" and ag["days_to_expiry"] == 350
    unit = client.get(f"/api/units/{setup['unit']}", headers=setup["h"]).get_json()["unit"]
    assert unit["status"] == "occupied"
    prop = client.get(f"/api/properties/{setup['property']}", headers=setup["h"]).get_json()["property"]
    assert prop["units"][0]["current_tenancy"]["tenant_name"] == "Ravi Kumar"
    assert prop["occupied_count"] == 1
    with app.app_context():
        assert DepositTransaction.query.filter_by(kind="received").count() == 1


def test_cannot_double_book_a_unit(client, owner_a, setup):
    assert do_move_in(client, setup).status_code == 201
    second = mk_tenant(client, owner_a, name="Second", phone="9000000002")
    r = client.post("/api/tenancies", headers=owner_a, json=move_in_body(setup["unit"], second["id"]))
    assert r.status_code == 409


def test_cannot_move_into_maintenance_or_archived_unit(client, setup):
    client.patch(f"/api/units/{setup['unit']}", headers=setup["h"], json={"status": "maintenance"})
    assert do_move_in(client, setup).status_code == 409
    client.patch(f"/api/units/{setup['unit']}", headers=setup["h"], json={"status": "available"})
    client.post(f"/api/units/{setup['unit']}/archive", headers=setup["h"])
    assert do_move_in(client, setup).status_code == 409


def test_move_in_validation(client, setup):
    bad = move_in_body(setup["unit"], setup["tenant"])
    bad["agreement"]["end_date"] = "2026-10-01"  # before move-in
    r = client.post("/api/tenancies", headers=setup["h"], json=bad)
    assert r.status_code == 422
    neg = move_in_body(setup["unit"], setup["tenant"], deposit_received="-1")
    assert client.post("/api/tenancies", headers=setup["h"], json=neg).status_code == 422
    # failed attempts left the unit untouched
    assert client.get(f"/api/units/{setup['unit']}", headers=setup["h"]).get_json()["unit"]["status"] == "available"


def test_move_in_without_deposit_records_no_ledger_row(client, app, setup):
    assert do_move_in(client, setup, deposit_received="0").status_code == 201
    with app.app_context():
        assert DepositTransaction.query.count() == 0


def test_cross_owner_move_in_is_rejected(client, owner_a, owner_b, setup):
    # owner B tries to put B's tenant into A's unit, and A's tenant into B's unit
    tb = mk_tenant(client, owner_b, name="B Tenant", phone="9111111111")
    r1 = client.post("/api/tenancies", headers=owner_b, json=move_in_body(setup["unit"], tb["id"]))
    assert r1.status_code == 404
    pb = mk_property(client, owner_b, name="B House")
    r2 = client.post("/api/tenancies", headers=owner_b, json=move_in_body(pb["units"][0]["id"], setup["tenant"]))
    assert r2.status_code == 404


def test_tenancy_visibility_is_owner_scoped(client, owner_b, setup):
    ten = do_move_in(client, setup).get_json()["tenancy"]
    assert client.get(f"/api/tenancies/{ten['id']}", headers=owner_b).status_code == 404
    assert client.post(f"/api/tenancies/{ten['id']}/end", headers=owner_b, json={"move_out_date": "2026-11-10"}).status_code == 404
    assert client.get("/api/tenancies", headers=owner_b).get_json()["total"] == 0
    assert client.get("/api/agreements", headers=owner_b).get_json()["total"] == 0
    assert client.get(f"/api/units/{setup['unit']}/history", headers=owner_b).status_code == 404


# ---- move out ------------------------------------------------------------------
def test_end_tenancy_frees_unit_and_closes_agreement(client, setup):
    ten = do_move_in(client, setup).get_json()["tenancy"]
    r = client.post(f"/api/tenancies/{ten['id']}/end", headers=setup["h"], json={"move_out_date": "2026-11-10"})
    assert r.status_code == 200
    out = r.get_json()["tenancy"]
    assert out["status"] == "ended" and out["move_out_date"] == "2026-11-10"
    assert out["agreements"][0]["status"] == "terminated"  # left before the agreement end date
    assert client.get(f"/api/units/{setup['unit']}", headers=setup["h"]).get_json()["unit"]["status"] == "available"
    # the unit can be rented again and keeps its history
    t2 = mk_tenant(client, setup["h"], name="Next Tenant", phone="9000000009")
    assert client.post("/api/tenancies", headers=setup["h"],
                       json=move_in_body(setup["unit"], t2["id"], move_in_date="2026-11-12")).status_code == 201
    hist = client.get(f"/api/units/{setup['unit']}/history", headers=setup["h"]).get_json()["items"]
    assert [h["status"] for h in hist] == ["active", "ended"]


def test_end_tenancy_rules(client, setup):
    ten = do_move_in(client, setup).get_json()["tenancy"]
    url = f"/api/tenancies/{ten['id']}/end"
    assert client.post(url, headers=setup["h"], json={"move_out_date": "2026-10-01"}).status_code == 422  # before move-in
    assert client.post(url, headers=setup["h"], json={"move_out_date": "2026-12-01"}).status_code == 422  # future
    assert client.post(url, headers=setup["h"], json={"move_out_date": "2026-11-10"}).status_code == 200
    assert client.post(url, headers=setup["h"], json={"move_out_date": "2026-11-11"}).status_code == 409  # already ended


def test_cannot_archive_tenant_with_active_tenancy(client, setup):
    ten = do_move_in(client, setup).get_json()["tenancy"]
    assert client.post(f"/api/tenants/{setup['tenant']}/archive", headers=setup["h"]).status_code == 409
    client.post(f"/api/tenancies/{ten['id']}/end", headers=setup["h"], json={"move_out_date": "2026-11-10"})
    assert client.post(f"/api/tenants/{setup['tenant']}/archive", headers=setup["h"]).status_code == 200


# ---- agreements ---------------------------------------------------------------
def test_renewal_applies_escalation_and_keeps_history(client, setup):
    ten = do_move_in(client, setup).get_json()["tenancy"]
    old = ten["agreements"][0]
    r = client.post(f"/api/agreements/{old['id']}/renew", headers=setup["h"], json={"end_date": "2028-10-31"})
    assert r.status_code == 201, r.get_json()
    new = r.get_json()["agreement"]
    assert new["start_date"] == "2027-11-01"  # day after the old term ends
    assert new["monthly_rent"] == "12600.00"  # 12000 + 5%
    assert new["renewed_from_id"] == old["id"] and new["status"] == "active"
    agreements = client.get(f"/api/tenancies/{ten['id']}", headers=setup["h"]).get_json()["tenancy"]["agreements"]
    assert sorted(a["status"] for a in agreements) == ["active", "renewed"]
    # the superseded agreement cannot be renewed again
    assert client.post(f"/api/agreements/{old['id']}/renew", headers=setup["h"], json={"end_date": "2029-10-31"}).status_code == 409


def test_renewal_custom_rent_and_validation(client, setup):
    old = do_move_in(client, setup).get_json()["tenancy"]["agreements"][0]
    url = f"/api/agreements/{old['id']}/renew"
    assert client.post(url, headers=setup["h"], json={"end_date": "2027-01-01", "start_date": "2027-11-01"}).status_code == 422
    r = client.post(url, headers=setup["h"], json={"end_date": "2028-10-31", "monthly_rent": "15000"})
    assert r.get_json()["agreement"]["monthly_rent"] == "15000.00"


def test_expiry_is_derived_and_listed(client, setup, monkeypatch):
    ten = do_move_in(client, setup).get_json()["tenancy"]
    lst = client.get("/api/agreements?expiring_within=400", headers=setup["h"]).get_json()
    assert lst["total"] == 1 and lst["items"][0]["tenant_name"] == "Ravi Kumar"
    assert client.get("/api/agreements?expiring_within=30", headers=setup["h"]).get_json()["total"] == 0
    # time passes beyond the end date: status shows expired without any background job
    monkeypatch.setattr(utils, "today_ist", lambda: date(2027, 11, 5))
    a = client.get(f"/api/tenancies/{ten['id']}", headers=setup["h"]).get_json()["tenancy"]["agreements"][0]
    assert a["status"] == "active" and a["effective_status"] == "expired" and a["days_to_expiry"] < 0
    assert client.get("/api/agreements?status=expired", headers=setup["h"]).get_json()["total"] == 1
    assert client.get("/api/agreements?status=active", headers=setup["h"]).get_json()["total"] == 0


def test_agreement_edit_limited_to_safe_fields(client, setup):
    ag = do_move_in(client, setup).get_json()["tenancy"]["agreements"][0]
    ok = client.patch(f"/api/agreements/{ag['id']}", headers=setup["h"], json={"grace_days": 5, "notes": "Pets allowed"})
    assert ok.status_code == 200 and ok.get_json()["agreement"]["grace_days"] == 5
    for field in ({"monthly_rent": "1"}, {"end_date": "2030-01-01"}, {"status": "terminated"}, {"tenancy_id": 99}):
        assert client.patch(f"/api/agreements/{ag['id']}", headers=setup["h"], json=field).status_code == 422


def test_database_allows_only_one_active_agreement_per_tenancy(app, client, setup):
    from sqlalchemy.exc import IntegrityError
    from app.models import RentalAgreement
    ten = do_move_in(client, setup).get_json()["tenancy"]
    with app.app_context():
        base = db.session.get(RentalAgreement, ten["agreements"][0]["id"])
        db.session.add(RentalAgreement(owner_id=base.owner_id, tenancy_id=base.tenancy_id, start_date=date(2027, 1, 1),
                                       end_date=date(2027, 12, 1), monthly_rent=1, status="active"))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
