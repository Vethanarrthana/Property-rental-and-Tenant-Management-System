from datetime import date
from decimal import Decimal

import pytest

from app import utils
from app.extensions import db
from app.models import RentCharge
from .conftest import PROPERTY, auth_headers, make_user
from .test_invites import invite_token
from .test_tenancies import mk_property, mk_tenant, move_in_body


@pytest.fixture()
def clock(monkeypatch):
    def set_today(d):
        monkeypatch.setattr(utils, "today_ist", lambda: d)
    set_today(date(2026, 11, 15))
    return set_today


def new_tenancy(client, h, n=1, move_in="2026-11-01", **kw):
    """A fresh property, tenant and tenancy. Rent 12000, due on the 5th, 3 grace days, 50/day late fee."""
    p = mk_property(client, h, name=f"Villa {n}", units=[{"label": "Whole house", "monthly_rent": "12000"}])
    t = mk_tenant(client, h, name=f"Tenant {n}", phone=f"90000000{n:02d}")
    ag = {"end_date": "2027-12-31", "monthly_rent": "12000", "security_deposit": "0", "late_fee_per_day": "50", "grace_days": 3}
    ag.update(kw.pop("agreement", {}))
    body = move_in_body(p["units"][0]["id"], t["id"], move_in_date=move_in, agreement=ag, deposit_received="0", **kw)
    r = client.post("/api/tenancies", headers=h, json=body)
    assert r.status_code == 201, r.get_json()
    return r.get_json()["tenancy"]["id"]


def charges(client, h, month=None, **params):
    qs = "&".join([f"month={month}"] if month else []) + "".join(f"&{k}={v}" for k, v in params.items())
    r = client.get(f"/api/rent/charges?{qs}", headers=h)
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def ledger_of(client, h, tid):
    return client.get(f"/api/tenancies/{tid}/ledger", headers=h).get_json()


def pay(client, h, tid, amount, paid_on="2026-11-10", method="upi", **kw):
    return client.post("/api/payments", headers=h, json={"tenancy_id": tid, "amount": str(amount), "paid_on": paid_on,
                                                         "method": method, **kw})


def by_desc(led, text):
    return next(c for c in led["charges"] if text in c["description"] and not c["is_void"])


# ---- generation ------------------------------------------------------------------
def test_move_in_creates_first_charge_with_overdue_info(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    items = charges(client, owner_a, "2026-11")["items"]
    assert len(items) == 1
    c = items[0]
    assert c["amount"] == "12000.00" and c["due_date"] == "2026-11-05" and c["status"] == "unpaid"
    assert c["is_overdue"] and c["days_overdue"] == 10 and c["tenant_name"] == "Tenant 1"
    assert c["description"] == "Rent for Nov 2026"


def test_generation_is_monthly_and_idempotent(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    clock(date(2027, 1, 20))
    assert client.post("/api/rent/generate", headers=owner_a).get_json()["created"] == 2  # Dec and Jan
    assert client.post("/api/rent/generate", headers=owner_a).get_json()["created"] == 0
    assert charges(client, owner_a, "2026-12")["items"][0]["due_date"] == "2026-12-05"
    assert len(ledger_of(client, owner_a, tid)["charges"]) == 3


def test_first_month_is_charged_by_days(client, owner_a, clock):
    tid = new_tenancy(client, owner_a, move_in="2026-11-20")
    c = ledger_of(client, owner_a, tid)["charges"][0]
    assert c["amount"] == "4400.00"  # 11 of 30 days of 12000
    assert c["description"] == "Rent for Nov 2026 (11 of 30 days)"
    assert c["due_date"] == "2026-11-20"  # not due before the tenant arrives


def test_rent_can_start_later_than_move_in_so_old_months_are_not_back_billed(client, owner_a, clock):
    tid = new_tenancy(client, owner_a, move_in="2026-06-01", rent_start_date="2026-11-01")
    led = ledger_of(client, owner_a, tid)
    assert [c["description"] for c in led["charges"]] == ["Rent for Nov 2026"]
    tid2 = new_tenancy(client, owner_a, n=2, move_in="2026-10-01", rent_start_date="2026-12-01")
    assert ledger_of(client, owner_a, tid2)["charges"] == []  # rent has not started yet


def test_change_rent_start_reprices_and_can_move_back(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    r = client.patch(f"/api/tenancies/{tid}/rent-start", headers=owner_a, json={"rent_start_date": "2026-11-16"})
    assert r.status_code == 200
    live = [c for c in r.get_json()["charges"] if not c["is_void"]]
    assert len(live) == 1 and live[0]["amount"] == "6000.00" and live[0]["due_date"] == "2026-11-16"
    # earlier than move-in is refused
    assert client.patch(f"/api/tenancies/{tid}/rent-start", headers=owner_a, json={"rent_start_date": "2026-10-01"}).status_code == 422
    # start moved to a future month: this month's charge is cancelled
    r = client.patch(f"/api/tenancies/{tid}/rent-start", headers=owner_a, json={"rent_start_date": "2026-12-01"})
    assert [c for c in r.get_json()["charges"] if not c["is_void"]] == []
    # and moving it back brings the charge back at full price
    r = client.patch(f"/api/tenancies/{tid}/rent-start", headers=owner_a, json={"rent_start_date": "2026-11-01"})
    live = [c for c in r.get_json()["charges"] if not c["is_void"]]
    assert len(live) == 1 and live[0]["amount"] == "12000.00"


# ---- payments ---------------------------------------------------------------------
def test_partial_then_full_payment_and_receipts(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    owner_id = client.get("/api/auth/me", headers=owner_a).get_json()["user"]["id"]
    r = pay(client, owner_a, tid, 8000)
    assert r.status_code == 201
    body = r.get_json()
    assert body["payment"]["receipt_number"] == f"R{owner_id}-2026-00001"
    assert body["balance"]["outstanding"] == "4000.00"
    c = charges(client, owner_a, "2026-11")["items"][0]
    assert c["status"] == "partial" and c["paid"] == "8000.00" and c["outstanding"] == "4000.00" and c["is_overdue"]
    r2 = pay(client, owner_a, tid, 4000, "2026-11-12", "cash")
    assert r2.get_json()["payment"]["receipt_number"].endswith("00002")
    assert charges(client, owner_a, "2026-11")["items"][0]["status"] == "paid"
    assert client.get("/api/rent/charges?overdue=true", headers=owner_a).get_json()["items"] == []


def test_payments_clear_the_oldest_charges_first(client, owner_a, clock):
    clock(date(2027, 1, 20))
    tid = new_tenancy(client, owner_a)  # Nov, Dec and Jan are all due
    pay(client, owner_a, tid, 15000, "2027-01-20")
    led = ledger_of(client, owner_a, tid)
    assert by_desc(led, "Nov")["status"] == "paid"
    dec = by_desc(led, "Dec")
    assert dec["status"] == "partial" and dec["paid"] == "3000.00"
    assert by_desc(led, "Jan")["status"] == "unpaid"
    assert led["balance"] == {"charged": "36000.00", "paid": "15000.00", "outstanding": "21000.00", "credit": "0.00"}


def test_payment_can_target_a_specific_charge(client, owner_a, clock):
    clock(date(2027, 1, 20))
    tid = new_tenancy(client, owner_a)
    jan = by_desc(ledger_of(client, owner_a, tid), "Jan")
    pay(client, owner_a, tid, 12000, "2027-01-20", charge_id=jan["id"])
    led = ledger_of(client, owner_a, tid)
    assert by_desc(led, "Jan")["status"] == "paid" and by_desc(led, "Nov")["status"] == "unpaid"


def test_advance_payment_becomes_credit_and_covers_next_month(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    r = pay(client, owner_a, tid, 30000)
    assert r.get_json()["balance"]["credit"] == "18000.00" and r.get_json()["payment"]["unapplied"] == "18000.00"
    clock(date(2026, 12, 20))
    dec = charges(client, owner_a, "2026-12")["items"][0]  # opening the page creates December
    assert dec["status"] == "paid"
    assert ledger_of(client, owner_a, tid)["balance"]["credit"] == "6000.00"


def test_void_payment_restores_the_balance(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    p = pay(client, owner_a, tid, 12000).get_json()["payment"]
    assert charges(client, owner_a, "2026-11")["items"][0]["status"] == "paid"
    assert client.post(f"/api/payments/{p['id']}/void", headers=owner_a, json={}).status_code == 422  # reason needed
    r = client.post(f"/api/payments/{p['id']}/void", headers=owner_a, json={"reason": "Cheque bounced"})
    assert r.status_code == 200 and r.get_json()["balance"]["outstanding"] == "12000.00"
    assert charges(client, owner_a, "2026-11")["items"][0]["status"] == "unpaid"
    assert client.get("/api/payments", headers=owner_a).get_json()["items"] == []
    assert len(client.get("/api/payments?include_void=true", headers=owner_a).get_json()["items"]) == 1
    assert client.post(f"/api/payments/{p['id']}/void", headers=owner_a, json={"reason": "again"}).status_code == 409


def test_waived_charge_stays_void_and_its_payment_becomes_credit(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    pay(client, owner_a, tid, 12000)
    c = charges(client, owner_a, "2026-11")["items"][0]
    assert client.post(f"/api/charges/{c['id']}/void", headers=owner_a, json={"reason": "Waived by owner"}).status_code == 200
    assert charges(client, owner_a, "2026-11")["items"] == []
    assert len(charges(client, owner_a, "2026-11", include_void="true")["items"]) == 1
    assert client.post("/api/rent/generate", headers=owner_a).get_json()["created"] == 0  # not re-created
    bal = ledger_of(client, owner_a, tid)["balance"]
    assert bal["outstanding"] == "0.00" and bal["credit"] == "12000.00"  # the money is kept, not lost


def test_payment_validation(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    for bad in ({"amount": "0"}, {"amount": "-5"}, {"amount": "abc"}, {"method": "bitcoin"},
                {"paid_on": "2026-11-16"}, {"paid_on": "2026-10-01"}):
        assert pay(client, owner_a, tid, **{"amount": 100, **bad}).status_code == 422, bad
    other = new_tenancy(client, owner_a, n=2)
    first_tid_charge = by_desc(ledger_of(client, owner_a, other), "Nov")["id"]
    assert pay(client, owner_a, tid, 100, charge_id=first_tid_charge).status_code == 422  # another tenancy's charge


# ---- late fees and extra charges -----------------------------------------------------
def test_late_fee_accrues_after_grace_and_can_be_applied_once(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    c = charges(client, owner_a, "2026-11")["items"][0]
    assert c["accrued_late_fee"] == "350.00"  # 10 days late, 3 grace days, 50 a day
    r = client.post(f"/api/charges/{c['id']}/late-fee", headers=owner_a)
    assert r.status_code == 201 and r.get_json()["charge"]["amount"] == "350.00"
    assert r.get_json()["charge"]["charge_type"] == "late_fee"
    assert charges(client, owner_a, "2026-11")["items"][0]["accrued_late_fee"] == "0.00"
    assert client.post(f"/api/charges/{c['id']}/late-fee", headers=owner_a).status_code == 409
    assert ledger_of(client, owner_a, tid)["balance"]["outstanding"] == "12350.00"
    # waive it, then it can be applied again
    fee_id = r.get_json()["charge"]["id"]
    client.post(f"/api/charges/{fee_id}/void", headers=owner_a, json={"reason": "Waived"})
    assert client.post(f"/api/charges/{c['id']}/late-fee", headers=owner_a).status_code == 201


def test_no_late_fee_inside_grace_period_or_without_a_rule_or_when_paid(client, owner_a, clock):
    clock(date(2026, 11, 7))  # 2 days late, grace is 3
    tid = new_tenancy(client, owner_a)
    c = charges(client, owner_a, "2026-11")["items"][0]
    assert c["accrued_late_fee"] == "0.00"
    assert client.post(f"/api/charges/{c['id']}/late-fee", headers=owner_a).status_code == 409
    clock(date(2026, 11, 15))
    pay(client, owner_a, tid, 12000)
    assert client.post(f"/api/charges/{c['id']}/late-fee", headers=owner_a).status_code == 409  # already paid
    tid2 = new_tenancy(client, owner_a, n=2, agreement={"late_fee_per_day": "0"})
    c2 = by_desc(ledger_of(client, owner_a, tid2), "Nov")
    assert client.post(f"/api/charges/{c2['id']}/late-fee", headers=owner_a).status_code == 409


def test_manual_charge(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    r = client.post("/api/charges", headers=owner_a, json={"tenancy_id": tid, "charge_type": "utility", "amount": "850",
                                                             "due_date": "2026-11-20", "description": "Electricity, October"})
    assert r.status_code == 201 and r.get_json()["charge"]["status"] == "unpaid"
    assert client.post("/api/charges", headers=owner_a, json={"tenancy_id": tid, "charge_type": "rent", "amount": "1",
                                                              "due_date": "2026-11-20", "description": "Rent again"}).status_code == 422
    assert ledger_of(client, owner_a, tid)["balance"]["outstanding"] == "12850.00"


# ---- keeping charges right at move-out -------------------------------------------------
def test_move_out_charges_the_last_month_by_days_and_keeps_the_payment(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    pay(client, owner_a, tid, 12000)
    assert client.post(f"/api/tenancies/{tid}/end", headers=owner_a, json={"move_out_date": "2026-11-10"}).status_code == 200
    led = ledger_of(client, owner_a, tid)
    live = [c for c in led["charges"] if not c["is_void"]]
    assert len(live) == 1 and live[0]["amount"] == "4000.00" and live[0]["status"] == "paid"
    assert any(c["is_void"] and c["amount"] == "12000.00" for c in led["charges"])
    assert led["balance"]["credit"] == "8000.00" and led["balance"]["outstanding"] == "0.00"  # overpayment is kept


def test_late_recorded_move_out_cancels_later_months(client, owner_a, clock):
    clock(date(2026, 12, 3))
    tid = new_tenancy(client, owner_a)  # Nov and Dec charges exist
    client.post(f"/api/tenancies/{tid}/end", headers=owner_a, json={"move_out_date": "2026-11-20"})
    led = ledger_of(client, owner_a, tid)
    live = [c for c in led["charges"] if not c["is_void"]]
    assert [(c["description"], c["amount"]) for c in live] == [("Rent for Nov 2026 (20 of 30 days)", "8000.00")]
    assert client.post("/api/rent/generate", headers=owner_a).get_json()["created"] == 0
    assert client.get(f"/api/tenancies/{tid}", headers=owner_a).get_json()["tenancy"]["balance"]["outstanding"] == "8000.00"


# ---- receipts, export, job ---------------------------------------------------------------
def test_receipt_contents(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    p = pay(client, owner_a, tid, 15000, reference="UPI123").get_json()["payment"]
    r = client.get(f"/api/payments/{p['id']}/receipt", headers=owner_a).get_json()["receipt"]
    assert r["amount"] == "15000.00" and r["reference"] == "UPI123" and r["tenant"]["name"] == "Tenant 1"
    assert r["applied_to"] == [{"description": "Rent for Nov 2026", "amount": "12000.00"}]
    assert r["advance_credit"] == "3000.00" and r["unit"]["property_name"] == "Villa 1"


def test_csv_export_is_safe_against_formula_injection(client, owner_a, clock):
    p = mk_property(client, owner_a, name="=HYPERLINK(\"x\")", units=[{"label": "A", "monthly_rent": "100"}])
    t = mk_tenant(client, owner_a, name="@evil", phone="9000000077")
    r = client.post("/api/tenancies", headers=owner_a, json=move_in_body(p["units"][0]["id"], t["id"]))
    tid = r.get_json()["tenancy"]["id"]
    pay(client, owner_a, tid, 100)
    voided = pay(client, owner_a, tid, 50).get_json()["payment"]
    client.post(f"/api/payments/{voided['id']}/void", headers=owner_a, json={"reason": "typo"})
    res = client.get("/api/payments/export?month=2026-11", headers=owner_a)
    assert res.mimetype == "text/csv" and "payments-2026-11.csv" in res.headers["Content-Disposition"]
    rows = res.get_data(as_text=True).strip().splitlines()
    assert len(rows) == 2  # header + the one live payment
    assert "'@evil" in rows[1] and "'=HYPERLINK" in rows[1]


def test_job_endpoint_needs_the_secret(client, owner_a, clock, monkeypatch):
    new_tenancy(client, owner_a)
    clock(date(2026, 12, 10))
    assert client.post("/api/jobs/generate-rent").status_code == 404  # not configured
    monkeypatch.setenv("JOB_TOKEN", "s3cret-token")
    assert client.post("/api/jobs/generate-rent", headers={"X-Job-Token": "wrong"}).status_code == 404
    r = client.post("/api/jobs/generate-rent", headers={"X-Job-Token": "s3cret-token"})
    assert r.status_code == 200 and r.get_json()["created"] == 1  # December


# ---- isolation ---------------------------------------------------------------------------
def test_owners_cannot_see_or_change_each_others_money(client, owner_a, owner_b, clock):
    tid = new_tenancy(client, owner_a)
    p = pay(client, owner_a, tid, 5000).get_json()["payment"]
    c = charges(client, owner_a, "2026-11")["items"][0]
    assert charges(client, owner_b, "2026-11")["items"] == []
    assert client.get("/api/payments", headers=owner_b).get_json()["items"] == []
    assert client.get(f"/api/tenancies/{tid}/ledger", headers=owner_b).status_code == 404
    assert pay(client, owner_b, tid, 100).status_code == 404
    assert client.post(f"/api/payments/{p['id']}/void", headers=owner_b, json={"reason": "hijack"}).status_code == 404
    assert client.post(f"/api/charges/{c['id']}/void", headers=owner_b, json={"reason": "hijack"}).status_code == 404
    assert client.post(f"/api/charges/{c['id']}/late-fee", headers=owner_b).status_code == 404
    assert client.get(f"/api/payments/{p['id']}/receipt", headers=owner_b).status_code == 404
    assert client.patch(f"/api/tenancies/{tid}/rent-start", headers=owner_b, json={"rent_start_date": "2026-11-20"}).status_code == 404
    assert client.post("/api/charges", headers=owner_b, json={"tenancy_id": tid, "charge_type": "other", "amount": "1",
                                                             "due_date": "2026-11-20", "description": "Other charge"}).status_code == 404
    assert ledger_of(client, owner_a, tid)["balance"]["paid"] == "5000.00"  # untouched


def test_tenant_portal_ledger_and_receipts_are_private(client, owner_a, clock):
    tid_a = new_tenancy(client, owner_a, n=1)
    tid_b = new_tenancy(client, owner_a, n=2)
    pay_a = pay(client, owner_a, tid_a, 5000).get_json()["payment"]
    pay_b = pay(client, owner_a, tid_b, 700).get_json()["payment"]

    def tenant_headers(tenant_name, email):
        tenants = client.get("/api/tenants", headers=owner_a).get_json()["items"]
        t = next(x for x in tenants if x["full_name"] == tenant_name)
        token = invite_token(client, owner_a, t["id"])
        reg = client.post("/api/invites/accept", json={"token": token, "email": email, "password": "Tenant1234"}).get_json()
        return {"Authorization": f"Bearer {reg['access_token']}"}

    ha = tenant_headers("Tenant 1", "t1@example.com")
    hb = tenant_headers("Tenant 2", "t2@example.com")
    led = client.get(f"/api/portal/tenancies/{tid_a}/ledger", headers=ha).get_json()
    assert led["balance"]["outstanding"] == "7000.00" and len(led["payments"]) == 1
    assert client.get(f"/api/portal/payments/{pay_a['id']}/receipt", headers=ha).status_code == 200
    # tenant 2 cannot see tenant 1's ledger or receipt
    assert client.get(f"/api/portal/tenancies/{tid_a}/ledger", headers=hb).status_code == 404
    assert client.get(f"/api/portal/payments/{pay_a['id']}/receipt", headers=hb).status_code == 404
    assert client.get(f"/api/portal/payments/{pay_b['id']}/receipt", headers=ha).status_code == 404
    # tenants cannot use the owner money endpoints
    for url in ("/api/rent/charges", "/api/payments", f"/api/tenancies/{tid_a}/ledger"):
        assert client.get(url, headers=ha).status_code == 403
    assert client.post("/api/payments", headers=ha, json={"tenancy_id": tid_a, "amount": "1", "paid_on": "2026-11-10",
                                                          "method": "cash"}).status_code == 403


def test_database_blocks_duplicate_rent_and_late_fee_months(app, client, owner_a, clock):
    from sqlalchemy.exc import IntegrityError
    tid = new_tenancy(client, owner_a)

    def attempt(**kw):
        with app.app_context():
            first = RentCharge.query.filter_by(tenancy_id=tid).first()
            base = dict(owner_id=first.owner_id, tenancy_id=tid, period_month=first.period_month,
                        charge_type="rent", amount=Decimal("1"), due_date=first.due_date)
            db.session.add(RentCharge(**{**base, **kw}))
            try:
                db.session.commit()
                return "saved"
            except IntegrityError:
                db.session.rollback()
                return "blocked"

    assert attempt() == "blocked"                                  # a second rent charge for the same month
    assert attempt(amount=Decimal("-1"), is_void=True) == "blocked"  # money must be positive
    assert attempt(charge_type="late_fee") == "saved"               # one late fee is fine...
    assert attempt(charge_type="late_fee") == "blocked"             # ...a second is not
    assert attempt(charge_type="late_fee", is_void=True) == "saved"  # voided history can repeat
