from decimal import Decimal

from app.extensions import db
from app.models import Tenancy, Tenant, Unit, User
from .conftest import PROPERTY, make_user


def create_property(client, headers, **overrides):
    r = client.post("/api/properties", headers=headers, json={**PROPERTY, **overrides})
    assert r.status_code == 201, r.get_json()
    return r.get_json()["property"]


def test_create_property_with_unit(client, owner_a):
    p = create_property(client, owner_a)
    assert p["name"] == "Green Villa"
    assert len(p["units"]) == 1
    u = p["units"][0]
    assert u["monthly_rent"] == "12000.00"  # money is a string with 2 decimals
    assert u["status"] == "available"


def test_list_search_filter_and_counts(client, owner_a):
    create_property(client, owner_a)
    create_property(client, owner_a, name="Lake View", city="Chennai", property_type="apartment_building",
                    units=[{"label": "A1", "monthly_rent": "9000"}, {"label": "A2", "monthly_rent": "9500"}])
    r = client.get("/api/properties", headers=owner_a).get_json()
    assert r["total"] == 2
    lake = next(p for p in r["items"] if p["name"] == "Lake View")
    assert lake["unit_count"] == 2 and lake["occupied_count"] == 0
    assert client.get("/api/properties?search=lake", headers=owner_a).get_json()["total"] == 1
    assert client.get("/api/properties?city=coimbatore", headers=owner_a).get_json()["total"] == 1
    assert client.get("/api/properties?type=house", headers=owner_a).get_json()["total"] == 1
    # LIKE wildcards are escaped, not interpreted
    assert client.get("/api/properties?search=%25", headers=owner_a).get_json()["total"] == 0


def test_validation_rules(client, owner_a):
    bad_unit = {**PROPERTY["units"][0], "monthly_rent": "-5"}
    r = client.post("/api/properties", headers=owner_a, json={**PROPERTY, "units": [bad_unit]})
    assert r.status_code == 422
    r = client.post("/api/properties", headers=owner_a, json={**PROPERTY, "pincode": "12ab"})
    assert r.status_code == 422 and "pincode" in r.get_json()["error"]["fields"]
    r = client.post("/api/properties", headers=owner_a, json={**PROPERTY, "property_type": "castle"})
    assert r.status_code == 422
    dup = {**PROPERTY, "units": [PROPERTY["units"][0], {**PROPERTY["units"][0], "label": "whole HOUSE"}]}
    assert client.post("/api/properties", headers=owner_a, json=dup).status_code == 422
    # cannot create an occupied unit directly
    occ = {**PROPERTY, "units": [{**PROPERTY["units"][0], "status": "occupied"}]}
    assert client.post("/api/properties", headers=owner_a, json=occ).status_code == 422
    # owner_id cannot be injected
    assert client.post("/api/properties", headers=owner_a, json={**PROPERTY, "owner_id": 999}).status_code == 422


def test_update_property(client, owner_a):
    p = create_property(client, owner_a)
    r = client.patch(f"/api/properties/{p['id']}", headers=owner_a, json={"name": "Green Villa II", "city": "Erode"})
    assert r.status_code == 200 and r.get_json()["property"]["city"] == "Erode"


def test_owner_cannot_touch_another_owners_property(client, owner_a, owner_b):
    p = create_property(client, owner_a)
    pid, uid = p["id"], p["units"][0]["id"]
    # reads, writes, archives and unit operations all answer 404 (not 403): no ID enumeration
    assert client.get(f"/api/properties/{pid}", headers=owner_b).status_code == 404
    assert client.patch(f"/api/properties/{pid}", headers=owner_b, json={"name": "Hijack"}).status_code == 404
    assert client.post(f"/api/properties/{pid}/archive", headers=owner_b).status_code == 404
    assert client.post(f"/api/properties/{pid}/units", headers=owner_b,
                       json={"label": "Sneaky", "monthly_rent": "1"}).status_code == 404
    assert client.get(f"/api/units/{uid}", headers=owner_b).status_code == 404
    assert client.patch(f"/api/units/{uid}", headers=owner_b, json={"monthly_rent": "1"}).status_code == 404
    # and it never shows in B's lists
    assert client.get("/api/properties", headers=owner_b).get_json()["total"] == 0
    assert client.get("/api/units", headers=owner_b).get_json()["total"] == 0
    # A's data is untouched
    got = client.get(f"/api/properties/{pid}", headers=owner_a).get_json()["property"]
    assert got["name"] == "Green Villa"
    assert got["units"][0]["monthly_rent"] == "12000.00"


def test_add_and_update_unit(client, owner_a):
    p = create_property(client, owner_a, property_type="apartment_building")
    r = client.post(f"/api/properties/{p['id']}/units", headers=owner_a,
                    json={"label": "Flat 2B", "bedrooms": 2, "monthly_rent": "15000.50",
                          "facilities": ["parking", "parking", "lift"]})
    assert r.status_code == 201
    unit = r.get_json()["unit"]
    assert unit["facilities"] == ["lift", "parking"]  # de-duplicated and sorted
    assert unit["monthly_rent"] == "15000.50"
    dup = client.post(f"/api/properties/{p['id']}/units", headers=owner_a,
                      json={"label": "flat 2b", "monthly_rent": "1000"})
    assert dup.status_code == 422
    up = client.patch(f"/api/units/{unit['id']}", headers=owner_a, json={"monthly_rent": "16000", "status": "maintenance"})
    assert up.status_code == 200
    assert up.get_json()["unit"]["status"] == "maintenance"
    # partial update keeps untouched fields
    assert up.get_json()["unit"]["bedrooms"] == 2


def test_cannot_set_unit_occupied_by_hand(client, owner_a):
    p = create_property(client, owner_a)
    uid = p["units"][0]["id"]
    assert client.patch(f"/api/units/{uid}", headers=owner_a, json={"status": "occupied"}).status_code == 422


def test_occupied_unit_rules_and_archive_guard(app, client, owner_a):
    p = create_property(client, owner_a)
    uid = p["units"][0]["id"]
    with app.app_context():
        # simulate what Phase 2 tenancy assignment will do
        owner_id = User.query.filter_by(email="a@example.com").one().id
        unit = db.session.get(Unit, uid)
        unit.status = "occupied"
        t = Tenant(owner_id=owner_id, full_name="Ravi", phone="9000000000")
        db.session.add(t)
        db.session.flush()
        from datetime import date
        db.session.add(Tenancy(owner_id=owner_id, unit_id=uid, tenant_id=t.id, move_in_date=date(2026, 11, 1)))
        db.session.commit()
    assert client.patch(f"/api/units/{uid}", headers=owner_a, json={"status": "available"}).status_code == 409
    assert client.post(f"/api/units/{uid}/archive", headers=owner_a).status_code == 409
    assert client.post(f"/api/properties/{p['id']}/archive", headers=owner_a).status_code == 409
    # the listing rent can still be edited while occupied
    assert client.patch(f"/api/units/{uid}", headers=owner_a, json={"monthly_rent": "13000"}).status_code == 200


def test_archive_and_restore_property(client, owner_a):
    p = create_property(client, owner_a)
    assert client.post(f"/api/properties/{p['id']}/archive", headers=owner_a).status_code == 200
    assert client.get("/api/properties", headers=owner_a).get_json()["total"] == 0
    assert client.get("/api/properties?archived=true", headers=owner_a).get_json()["total"] == 1
    assert client.get("/api/units", headers=owner_a).get_json()["total"] == 0
    assert client.post(f"/api/properties/{p['id']}/units", headers=owner_a,
                       json={"label": "X", "monthly_rent": "1"}).status_code == 409
    assert client.post(f"/api/properties/{p['id']}/restore", headers=owner_a).status_code == 200
    assert client.get("/api/units", headers=owner_a).get_json()["total"] == 1


def test_db_constraints_back_up_the_api(app, client, owner_a):
    """Even if application code is bypassed, the database refuses bad data."""
    import pytest
    from sqlalchemy.exc import IntegrityError
    p = create_property(client, owner_a)
    with app.app_context():
        owner_id = User.query.filter_by(email="a@example.com").one().id
        db.session.add(Unit(owner_id=owner_id, property_id=p["id"], label="Bad", monthly_rent=Decimal("-1")))
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


def test_audit_log_written(app, client, owner_a):
    from app.models import AuditLog
    p = create_property(client, owner_a)
    with app.app_context():
        row = AuditLog.query.filter_by(action="property.create", entity_id=p["id"]).one()
        assert row.actor_id is not None


def test_timestamps_are_iso_8601(client, owner_a):
    p = create_property(client, owner_a)
    assert "T" in p["created_at"] and p["created_at"].endswith(("+00:00", "Z"))
