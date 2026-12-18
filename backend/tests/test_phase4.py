from datetime import date, timedelta

import pytest

from app import utils
from app.extensions import db
from app.models import Expense, MaintenanceRequest, utcnow
from .conftest import PROPERTY, auth_headers, make_user
from .test_invites import invite_token
from .test_rent import new_tenancy, ledger_of, pay
from .test_tenancies import mk_property, mk_tenant, move_in_body


@pytest.fixture()
def clock(monkeypatch):
    monkeypatch.setattr(utils, "today_ist", lambda: date(2026, 11, 15))


def vendor(client, h, name="Ravi Plumbing", trade="plumbing"):
    r = client.post("/api/vendors", headers=h, json={"name": name, "phone": "9811111111", "trade": trade})
    assert r.status_code == 201, r.get_json()
    return r.get_json()["vendor"]


def raise_request(client, h, unit_id, tenant_id=None, **kw):
    body = {"unit_id": unit_id, "category": "plumbing", "title": "Water leak in kitchen",
            "description": "Water drips under the sink every morning.", "priority": "high", **kw}
    if tenant_id:
        body["tenant_id"] = tenant_id
    r = client.post("/api/maintenance", headers=h, json=body)
    assert r.status_code == 201, r.get_json()
    return r.get_json()["request"]


def status(client, h, rid, to, note=None):
    return client.post(f"/api/maintenance/{rid}/status", headers=h, json={"status": to, "note": note})


def unit_of(client, h, tid):
    return client.get(f"/api/tenancies/{tid}", headers=h).get_json()["tenancy"]["unit"]["id"]


def tenant_login(client, owner_h, tenant_name, email):
    tenants = client.get("/api/tenants", headers=owner_h).get_json()["items"]
    t = next(x for x in tenants if x["full_name"] == tenant_name)
    token = invite_token(client, owner_h, t["id"])
    reg = client.post("/api/invites/accept", json={"token": token, "email": email, "password": "Tenant1234"}).get_json()
    return {"Authorization": f"Bearer {reg['access_token']}"}


# ---- vendors -----------------------------------------------------------------------
def test_vendor_crud_validation_and_archive(client, owner_a):
    v = vendor(client, owner_a)
    assert client.patch(f"/api/vendors/{v['id']}", headers=owner_a, json={"phone": "abc"}).status_code == 422
    assert client.patch(f"/api/vendors/{v['id']}", headers=owner_a, json={"trade": "electrician"}).get_json()["vendor"]["trade"] == "electrician"
    client.post(f"/api/vendors/{v['id']}/archive", headers=owner_a)
    assert client.get("/api/vendors", headers=owner_a).get_json()["total"] == 0
    assert client.get("/api/vendors?archived=true", headers=owner_a).get_json()["total"] == 1


def test_vendors_are_private(client, owner_a, owner_b):
    v = vendor(client, owner_a)
    assert client.get("/api/vendors", headers=owner_b).get_json()["total"] == 0
    assert client.patch(f"/api/vendors/{v['id']}", headers=owner_b, json={"name": "Hijack"}).status_code == 404
    assert client.post(f"/api/vendors/{v['id']}/archive", headers=owner_b).status_code == 404


# ---- maintenance workflow ----------------------------------------------------------------
def test_full_repair_path_with_history(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    unit = unit_of(client, owner_a, tid)
    v = vendor(client, owner_a)
    req = raise_request(client, owner_a, unit)
    assert req["status"] == "open" and req["updates"][0]["note"] == "Request logged"
    assert client.post(f"/api/maintenance/{req['id']}/assign", headers=owner_a, json={"vendor_id": v["id"]}).status_code == 200
    assert status(client, owner_a, req["id"], "in_progress").status_code == 200
    r = status(client, owner_a, req["id"], "resolved", "Replaced the washer")
    body = r.get_json()["request"]
    assert body["status"] == "resolved" and body["resolved_at"] is not None
    assert body["vendor"]["name"] == "Ravi Plumbing"
    notes = [u["note"] for u in body["updates"]]
    assert "Replaced the washer" in notes and any("Assigned to" in (n or "") for n in notes)
    assert all(u["author"] for u in body["updates"])  # every change records who made it


def test_illegal_moves_are_refused(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    req = raise_request(client, owner_a, unit_of(client, owner_a, tid))
    assert status(client, owner_a, req["id"], "resolved").status_code == 409        # skipped the workflow
    assert status(client, owner_a, req["id"], "in_progress").status_code == 409     # no vendor yet
    assert status(client, owner_a, req["id"], "closed").status_code == 422          # not an allowed owner step
    v = vendor(client, owner_a)
    client.post(f"/api/maintenance/{req['id']}/assign", headers=owner_a, json={"vendor_id": v["id"]})
    assert status(client, owner_a, req["id"], "assigned").status_code == 409        # already assigned


def test_archived_vendor_cannot_be_assigned(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    req = raise_request(client, owner_a, unit_of(client, owner_a, tid))
    v = vendor(client, owner_a)
    client.post(f"/api/vendors/{v['id']}/archive", headers=owner_a)
    r = client.post(f"/api/maintenance/{req['id']}/assign", headers=owner_a, json={"vendor_id": v["id"]})
    assert r.status_code == 422


def test_cost_creates_one_expense_that_follows_the_cost(app, client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    req = raise_request(client, owner_a, unit_of(client, owner_a, tid))
    r = client.patch(f"/api/maintenance/{req['id']}", headers=owner_a, json={"cost": "1500"})
    assert r.status_code == 200 and r.get_json()["request"]["cost"] == "1500.00"
    client.patch(f"/api/maintenance/{req['id']}", headers=owner_a, json={"cost": "1800.50"})
    assert client.patch(f"/api/maintenance/{req['id']}", headers=owner_a, json={"cost": "0"}).status_code == 422
    with app.app_context():
        rows = Expense.query.filter_by(maintenance_request_id=req["id"]).all()
        assert len(rows) == 1 and str(rows[0].amount) == "1800.50" and rows[0].category == "maintenance"


def test_owner_isolation_for_requests(client, owner_a, owner_b, clock):
    tid = new_tenancy(client, owner_a)
    req = raise_request(client, owner_a, unit_of(client, owner_a, tid))
    assert client.get(f"/api/maintenance/{req['id']}", headers=owner_b).status_code == 404
    assert status(client, owner_b, req["id"], "assigned").status_code == 404
    assert client.patch(f"/api/maintenance/{req['id']}", headers=owner_b, json={"cost": "1"}).status_code == 404
    assert client.get("/api/maintenance", headers=owner_b).get_json()["total"] == 0
    # owner B cannot raise a request against owner A's unit
    r = client.post("/api/maintenance", headers=owner_b, json={"unit_id": unit_of(client, owner_a, tid),
                    "category": "other", "title": "Sneaky", "description": "Should not be allowed"})
    assert r.status_code == 404


def test_list_filters(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    unit = unit_of(client, owner_a, tid)
    r1 = raise_request(client, owner_a, unit, title="Fan not working")
    raise_request(client, owner_a, unit, title="Tap dripping")
    status(client, owner_a, r1["id"], "assigned") if False else None
    v = vendor(client, owner_a)
    client.post(f"/api/maintenance/{r1['id']}/assign", headers=owner_a, json={"vendor_id": v["id"]})
    client.post(f"/api/maintenance/{r1['id']}/assign", headers=owner_a, json={"vendor_id": v["id"]})
    assert client.get("/api/maintenance?status=open", headers=owner_a).get_json()["total"] == 2  # open + assigned
    assert client.get("/api/maintenance?status=assigned", headers=owner_a).get_json()["total"] == 1


# ---- tenant reporting and confirmation ----------------------------------------------------
def test_tenant_reports_on_their_home_and_follows_it_to_closure(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    th = tenant_login(client, owner_a, "Tenant 1", "t1@example.com")
    r = client.post("/api/portal/maintenance", headers=th, json={"category": "electrical", "title": "Socket sparks",
                    "description": "The kitchen socket sparks when I plug in the mixer."})
    assert r.status_code == 201, r.get_json()
    req = r.get_json()["request"]
    assert req["status"] == "open" and req["tenant_name"] == "Tenant 1"
    rid = req["id"]
    assert client.post(f"/api/portal/maintenance/{rid}/confirm", headers=th).status_code == 409  # not resolved yet
    v = vendor(client, owner_a)
    client.post(f"/api/maintenance/{rid}/assign", headers=owner_a, json={"vendor_id": v["id"]})
    status(client, owner_a, rid, "in_progress")
    status(client, owner_a, rid, "resolved", "Rewired the socket")
    assert client.post(f"/api/portal/maintenance/{rid}/confirm", headers=th).get_json()["request"]["status"] == "closed"
    assert client.post(f"/api/portal/maintenance/{rid}/reopen", headers=th, json={"note": "Still broken"}).status_code == 409


def test_tenant_can_reopen_a_resolved_problem(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    th = tenant_login(client, owner_a, "Tenant 1", "t1@example.com")
    rid = client.post("/api/portal/maintenance", headers=th, json={"category": "plumbing", "title": "Leak returns",
                      "description": "The leak from last week is back."}).get_json()["request"]["id"]
    v = vendor(client, owner_a)
    client.post(f"/api/maintenance/{rid}/assign", headers=owner_a, json={"vendor_id": v["id"]})
    status(client, owner_a, rid, "resolved")
    r = client.post(f"/api/portal/maintenance/{rid}/reopen", headers=th, json={"note": "Still dripping"})
    assert r.status_code == 200 and r.get_json()["request"]["status"] == "reopened"
    # the owner works it again through the normal path
    client.post(f"/api/maintenance/{rid}/assign", headers=owner_a, json={"vendor_id": v["id"]})
    assert status(client, owner_a, rid, "in_progress").get_json()["request"]["status"] == "in_progress"


def test_reopen_window_is_fourteen_days(app, client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    th = tenant_login(client, owner_a, "Tenant 1", "t1@example.com")
    rid = client.post("/api/portal/maintenance", headers=th, json={"category": "other", "title": "Old issue",
                      "description": "Something from long ago."}).get_json()["request"]["id"]
    v = vendor(client, owner_a)
    client.post(f"/api/maintenance/{rid}/assign", headers=owner_a, json={"vendor_id": v["id"]})
    status(client, owner_a, rid, "resolved")
    with app.app_context():
        row = db.session.get(MaintenanceRequest, rid)
        row.resolved_at = utcnow() - timedelta(days=20)
        db.session.commit()
    assert client.post(f"/api/portal/maintenance/{rid}/reopen", headers=th, json={"note": "Too late"}).status_code == 409


def test_tenant_with_two_homes_must_choose(client, owner_a, clock):
    tid = new_tenancy(client, owner_a, n=1)
    th = tenant_login(client, owner_a, "Tenant 1", "t1@example.com")
    tenant_id = client.get(f"/api/tenancies/{tid}", headers=owner_a).get_json()["tenancy"]["tenant_id"]
    # the same tenant also rents a second home
    p2 = mk_property(client, owner_a, name="Second home", units=[{"label": "Flat", "monthly_rent": "5000"}])
    r = client.post("/api/tenancies", headers=owner_a, json=move_in_body(p2["units"][0]["id"], tenant_id, move_in_date="2026-11-01"))
    assert r.status_code == 201, r.get_json()
    homes = client.get("/api/portal/tenancies", headers=th).get_json()["items"]
    assert len(homes) == 2
    ambiguous = client.post("/api/portal/maintenance", headers=th, json={"category": "other", "title": "Which home",
                            "description": "Not clear which home this is."})
    assert ambiguous.status_code == 422
    unit_id = p2["units"][0]["id"]
    ok = client.post("/api/portal/maintenance", headers=th, json={"unit_id": unit_id, "category": "other",
                     "title": "Second home issue", "description": "This is about the flat."})
    assert ok.status_code == 201 and ok.get_json()["request"]["unit_id"] == unit_id


def test_tenant_without_active_tenancy_cannot_report(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    th = tenant_login(client, owner_a, "Tenant 1", "t1@example.com")
    client.post(f"/api/tenancies/{tid}/end", headers=owner_a, json={"move_out_date": "2026-11-10"})
    r = client.post("/api/portal/maintenance", headers=th, json={"category": "other", "title": "Ended home",
                    "description": "I moved out last week."})
    assert r.status_code == 409


def test_tenant_sees_only_their_own_requests(client, owner_a, clock):
    t1 = new_tenancy(client, owner_a, n=1)
    new_tenancy(client, owner_a, n=2)
    th1 = tenant_login(client, owner_a, "Tenant 1", "t1@example.com")
    th2 = tenant_login(client, owner_a, "Tenant 2", "t2@example.com")
    mine = client.post("/api/portal/maintenance", headers=th1, json={"category": "other", "title": "Tenant one issue",
                       "description": "Only tenant one can see this."}).get_json()["request"]
    assert [r["id"] for r in client.get("/api/portal/maintenance", headers=th1).get_json()["items"]] == [mine["id"]]
    assert client.get("/api/portal/maintenance", headers=th2).get_json()["items"] == []
    assert client.get(f"/api/portal/maintenance/{mine['id']}", headers=th2).status_code == 404
    assert client.post(f"/api/portal/maintenance/{mine['id']}/reopen", headers=th2, json={"note": "hijack"}).status_code == 404
    for url in ("/api/maintenance", "/api/vendors", "/api/tenancies"):
        assert client.get(url, headers=th1).status_code == 403


def test_owner_request_is_visible_to_the_tenant_it_is_for(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    tenant_id = client.get(f"/api/tenancies/{tid}", headers=owner_a).get_json()["tenancy"]["tenant_id"]
    req = raise_request(client, owner_a, unit_of(client, owner_a, tid), tenant_id=tenant_id)
    th = tenant_login(client, owner_a, "Tenant 1", "t1@example.com")
    assert client.get(f"/api/portal/maintenance/{req['id']}", headers=th).status_code == 200


# ---- deposit -----------------------------------------------------------------------------------
def deposit_tenancy(client, h, clock, amount="60000"):
    tid = new_tenancy(client, h)
    r = client.post(f"/api/tenancies/{tid}/deposit/received", headers=h, json={"amount": amount, "reason": "Deposit received"})
    assert r.status_code == 201, r.get_json()
    return tid


def dep(client, h, tid):
    return client.get(f"/api/tenancies/{tid}/deposit", headers=h).get_json()


def test_deposit_top_up_and_held_amount(client, owner_a, clock):
    tid = deposit_tenancy(client, owner_a, clock)
    client.post(f"/api/tenancies/{tid}/deposit/received", headers=owner_a, json={"amount": "10000", "reason": "Top up"})
    s = dep(client, owner_a, tid)["summary"]
    assert s["received"] == "70000.00" and s["held"] == "70000.00" and s["can_refund"] is False


def test_deductions_wait_until_move_out(client, owner_a, clock):
    tid = deposit_tenancy(client, owner_a, clock)
    r = client.post(f"/api/tenancies/{tid}/deposit/deductions", headers=owner_a, json={"amount": "2000", "reason": "Damaged door"})
    assert r.status_code == 409
    client.post(f"/api/tenancies/{tid}/end", headers=owner_a, json={"move_out_date": "2026-11-10"})
    r = client.post(f"/api/tenancies/{tid}/deposit/deductions", headers=owner_a, json={"amount": "2000", "reason": "Damaged door"})
    assert r.status_code == 201
    s = dep(client, owner_a, tid)["summary"]
    assert s["held"] == "60000.00" and s["pending_deductions"] == "2000.00"  # proposed, not yet applied
    assert s["can_refund"] is False


def test_tenant_disputes_then_owner_approves(client, owner_a, clock):
    tid = deposit_tenancy(client, owner_a, clock)
    client.post(f"/api/tenancies/{tid}/end", headers=owner_a, json={"move_out_date": "2026-11-10"})
    client.post(f"/api/tenancies/{tid}/deposit/deductions", headers=owner_a, json={"amount": "2000", "reason": "Damaged door"})
    tx = dep(client, owner_a, tid)["transactions"][-1]
    th = tenant_login(client, owner_a, "Tenant 1", "t1@example.com")
    assert client.post(f"/api/portal/deposit-transactions/{tx['id']}/dispute", headers=th, json={"reason": "Door was already broken"}).status_code == 200
    assert dep(client, owner_a, tid)["transactions"][-1]["status"] == "disputed"
    r = client.post(f"/api/deposit-transactions/{tx['id']}/resolve", headers=owner_a, json={"decision": "approve", "note": "Checked photos"})
    assert r.status_code == 200 and r.get_json()["summary"]["held"] == "58000.00"


def test_rejected_deduction_does_not_reduce_held(client, owner_a, clock):
    tid = deposit_tenancy(client, owner_a, clock)
    client.post(f"/api/tenancies/{tid}/end", headers=owner_a, json={"move_out_date": "2026-11-10"})
    client.post(f"/api/tenancies/{tid}/deposit/deductions", headers=owner_a, json={"amount": "2000", "reason": "Scratch"})
    tx = dep(client, owner_a, tid)["transactions"][-1]
    client.post(f"/api/deposit-transactions/{tx['id']}/resolve", headers=owner_a, json={"decision": "reject"})
    s = dep(client, owner_a, tid)["summary"]
    assert s["held"] == "60000.00" and s["pending_deductions"] == "0.00"


def test_tenant_can_only_dispute_proposed_deductions_of_their_own_tenancy(client, owner_a, clock):
    tid = deposit_tenancy(client, owner_a, clock)
    client.post(f"/api/tenancies/{tid}/end", headers=owner_a, json={"move_out_date": "2026-11-10"})
    client.post(f"/api/tenancies/{tid}/deposit/deductions", headers=owner_a, json={"amount": "100", "reason": "Bulb"})
    tx = dep(client, owner_a, tid)["transactions"][-1]
    new_tenancy(client, owner_a, n=2)
    other = tenant_login(client, owner_a, "Tenant 2", "t2@example.com")
    assert client.post(f"/api/portal/deposit-transactions/{tx['id']}/dispute", headers=other, json={"reason": "Not mine"}).status_code == 404
    th = tenant_login(client, owner_a, "Tenant 1", "t1@example.com")
    client.post(f"/api/portal/deposit-transactions/{tx['id']}/dispute", headers=th, json={"reason": "Not my fault"})
    assert client.post(f"/api/portal/deposit-transactions/{tx['id']}/dispute", headers=th, json={"reason": "Again please"}).status_code == 409


def test_outstanding_rent_is_settled_from_the_deposit_in_the_ledger(client, owner_a, clock):
    tid = deposit_tenancy(client, owner_a, clock)
    # rent is 12000 a month; moving out on 10 Nov charges 10 of 30 days = 4000; the tenant paid 1000 earlier
    pay(client, owner_a, tid, 1000, "2026-11-05")
    client.post(f"/api/tenancies/{tid}/end", headers=owner_a, json={"move_out_date": "2026-11-10"})
    assert ledger_of(client, owner_a, tid)["balance"]["outstanding"] == "3000.00"
    r = client.post(f"/api/tenancies/{tid}/deposit/outstanding-rent", headers=owner_a)
    assert r.status_code == 201
    tx = r.get_json()["transactions"][-1]
    assert tx["amount"] == "3000.00" and tx["reason"] == "Unpaid rent and charges"
    # while only proposed, the debt is counted once: 60000 held - 3000 proposed = 57000 refundable
    assert dep(client, owner_a, tid)["summary"]["suggested_refund"] == "57000.00"
    assert client.post(f"/api/deposit-transactions/{tx['id']}/resolve", headers=owner_a, json={"decision": "approve"}).status_code == 200
    led = ledger_of(client, owner_a, tid)
    assert led["balance"]["outstanding"] == "0.00"  # the deposit cleared the rent
    assert any(p["method"] == "deposit" and p["amount"] == "3000.00" for p in led["payments"])
    s = dep(client, owner_a, tid)["summary"]
    assert s["held"] == "57000.00" and s["outstanding_rent"] == "0.00"
    assert s["suggested_refund"] == "57000.00"  # still counted once


def test_outstanding_rent_deduction_refused_when_nothing_owed(client, owner_a, clock):
    tid = deposit_tenancy(client, owner_a, clock)
    pay(client, owner_a, tid, 12000, "2026-11-10")
    client.post(f"/api/tenancies/{tid}/end", headers=owner_a, json={"move_out_date": "2026-11-10"})
    assert client.post(f"/api/tenancies/{tid}/deposit/outstanding-rent", headers=owner_a).status_code == 409


def test_refund_rules(client, owner_a, clock):
    tid = deposit_tenancy(client, owner_a, clock)
    client.post(f"/api/tenancies/{tid}/end", headers=owner_a, json={"move_out_date": "2026-11-10"})
    client.post(f"/api/tenancies/{tid}/deposit/deductions", headers=owner_a, json={"amount": "2000", "reason": "Damage"})
    refund_url = f"/api/tenancies/{tid}/deposit/refund"
    assert client.post(refund_url, headers=owner_a, json={"amount": "100"}).status_code == 409  # a proposal is still open
    tx = dep(client, owner_a, tid)["transactions"][-1]
    client.post(f"/api/deposit-transactions/{tx['id']}/resolve", headers=owner_a, json={"decision": "approve"})
    assert client.post(refund_url, headers=owner_a, json={"amount": "58001"}).status_code == 422  # more than held
    r = client.post(refund_url, headers=owner_a, json={"amount": "58000", "reason": "Final settlement"})
    assert r.status_code == 201
    s = r.get_json()["summary"]
    assert s["refunded"] == "58000.00" and s["held"] == "0.00"
    assert client.post(refund_url, headers=owner_a, json={"amount": "1"}).status_code == 422  # nothing left


def test_deduction_larger_than_held_cannot_be_approved(client, owner_a, clock):
    tid = deposit_tenancy(client, owner_a, clock, amount="1000")
    client.post(f"/api/tenancies/{tid}/end", headers=owner_a, json={"move_out_date": "2026-11-10"})
    client.post(f"/api/tenancies/{tid}/deposit/deductions", headers=owner_a, json={"amount": "5000", "reason": "Huge damage"})
    tx = dep(client, owner_a, tid)["transactions"][-1]
    assert client.post(f"/api/deposit-transactions/{tx['id']}/resolve", headers=owner_a, json={"decision": "approve"}).status_code == 409


def test_deposit_is_private_and_tenant_view_hides_owner_names(client, owner_a, owner_b, clock):
    tid = deposit_tenancy(client, owner_a, clock)
    assert client.get(f"/api/tenancies/{tid}/deposit", headers=owner_b).status_code == 404
    assert client.post(f"/api/tenancies/{tid}/deposit/received", headers=owner_b, json={"amount": "1", "reason": "hijack"}).status_code == 404
    client.post(f"/api/tenancies/{tid}/end", headers=owner_a, json={"move_out_date": "2026-11-10"})
    client.post(f"/api/tenancies/{tid}/deposit/deductions", headers=owner_a, json={"amount": "100", "reason": "Bulb"})
    th = tenant_login(client, owner_a, "Tenant 1", "t1@example.com")
    body = client.get(f"/api/portal/tenancies/{tid}/deposit", headers=th).get_json()
    assert body["summary"]["held"] == "60000.00" and body["transactions"]
    assert all("created_by" not in t for t in body["transactions"])
    assert client.get(f"/api/tenancies/{tid}/deposit", headers=th).status_code == 403


def test_refund_estimate_counts_damage_and_unpaid_rent_once_each(client, owner_a, clock):
    tid = deposit_tenancy(client, owner_a, clock)
    pay(client, owner_a, tid, 1000, "2026-11-05")
    client.post(f"/api/tenancies/{tid}/end", headers=owner_a, json={"move_out_date": "2026-11-10"})  # owes 3000
    client.post(f"/api/tenancies/{tid}/deposit/deductions", headers=owner_a, json={"amount": "2000", "reason": "Broken door"})
    # held 60000 - proposed damage 2000 - unpaid rent 3000 (no rent proposal yet) = 55000
    assert dep(client, owner_a, tid)["summary"]["suggested_refund"] == "55000.00"



def test_owner_can_reopen_a_closed_request_with_a_reason(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    req = raise_request(client, owner_a, unit_of(client, owner_a, tid))
    v = vendor(client, owner_a)
    client.post(f"/api/maintenance/{req['id']}/assign", headers=owner_a, json={"vendor_id": v["id"]})
    status(client, owner_a, req["id"], "resolved")
    client.post(f"/api/maintenance/{req['id']}/close", headers=owner_a)
    assert status(client, owner_a, req["id"], "reopened").status_code == 409  # a reason is required
    r = status(client, owner_a, req["id"], "reopened", "Leak came back under the sink")
    assert r.status_code == 200 and r.get_json()["request"]["status"] == "reopened"
