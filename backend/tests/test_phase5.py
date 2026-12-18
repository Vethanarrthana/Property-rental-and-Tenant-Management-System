from datetime import date

import pytest

from app import utils
from app.extensions import db
from app.models import AuditLog, Notification
from .conftest import auth_headers, make_user
from .test_invites import invite_token
from .test_phase4 import tenant_login, vendor, raise_request, unit_of
from .test_rent import new_tenancy, pay

JOB = {"X-Job-Token": "job-secret-123"}


@pytest.fixture()
def clock(monkeypatch):
    state = {"d": date(2026, 11, 15)}
    monkeypatch.setattr(utils, "today_ist", lambda: state["d"])
    return lambda d: state.update(d=d)


@pytest.fixture()
def emails(monkeypatch):
    sent = []
    monkeypatch.setattr("app.services.notify.send_email", lambda to, subject, body: sent.append((to, subject, body)) or True)
    monkeypatch.setattr("app.services.mailer.send_email", lambda to, subject, body: sent.append((to, subject, body)) or True)
    return sent


@pytest.fixture()
def job_token(monkeypatch):
    monkeypatch.setenv("JOB_TOKEN", "job-secret-123")


# ---- dashboard ----------------------------------------------------------------------
def test_dashboard_numbers(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)  # one house, rent 12000, moved in 1 Nov
    pay(client, owner_a, tid, 5000, "2026-11-10")
    d = client.get("/api/dashboard", headers=owner_a).get_json()
    assert d["properties"] == 1 and d["units"] == {"total": 1, "occupied": 1, "vacant": 0, "under_maintenance": 0}
    assert d["occupancy_percent"] == 100.0
    assert d["this_month"] == {"expected": "12000.00", "collected": "5000.00", "outstanding": "7000.00", "expenses": "0.00"}
    assert d["overdue"]["count"] == 1 and d["overdue"]["amount"] == "7000.00"
    assert d["overdue"]["items"][0]["days_overdue"] == 10
    assert len(d["series"]) == 6 and d["series"][-1]["month"] == "2026-11"
    assert d["series"][-1]["collected"] == "5000.00"
    assert d["per_property"][0]["occupancy"] == 100.0


def test_dashboard_counts_vacant_units_and_repairs(client, owner_a, clock):
    new_tenancy(client, owner_a)
    client.post("/api/properties", headers=owner_a, json={"name": "Empty flat", "address_line": "9 Lake Rd", "city": "Chennai",
                "state": "TN", "pincode": "600001", "property_type": "house", "units": [{"label": "Whole", "monthly_rent": "8000"}]})
    unit = unit_of(client, owner_a, new_tenancy(client, owner_a, n=5))
    raise_request(client, owner_a, unit, title="Broken fan")
    d = client.get("/api/dashboard", headers=owner_a).get_json()
    assert d["units"]["total"] == 3 and d["units"]["occupied"] == 2 and d["units"]["vacant"] == 1
    assert d["occupancy_percent"] == 66.7
    assert d["open_repairs"]["count"] == 1 and d["open_repairs"]["items"][0]["title"] == "Broken fan"


def test_dashboard_lists_agreements_expiring_within_sixty_days(client, owner_a, clock):
    new_tenancy(client, owner_a)  # agreement ends 31 Dec 2027
    d = client.get("/api/dashboard", headers=owner_a).get_json()
    assert d["expiring_agreements"] == []
    clock(date(2027, 11, 5))
    d = client.get("/api/dashboard", headers=owner_a).get_json()
    assert len(d["expiring_agreements"]) == 1 and d["expiring_agreements"][0]["days_left"] == 56


def test_dashboard_is_private(client, owner_a, owner_b, clock):
    new_tenancy(client, owner_a)
    d = client.get("/api/dashboard", headers=owner_b).get_json()
    assert d["properties"] == 0 and d["units"]["total"] == 0 and d["overdue"]["count"] == 0


# ---- expenses and reports ----------------------------------------------------------------
def add_expense(client, h, prop_id, **kw):
    body = {"property_id": prop_id, "category": "utilities", "amount": "800", "spent_on": "2026-11-12", "note": "Electricity", **kw}
    return client.post("/api/expenses", headers=h, json=body)


def property_id_of(client, h, tid):
    unit = client.get(f"/api/tenancies/{tid}", headers=h).get_json()["tenancy"]["unit"]
    return unit["property_id"]


def test_expenses_crud_and_totals(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    pid = property_id_of(client, owner_a, tid)
    r = add_expense(client, owner_a, pid)
    assert r.status_code == 201 and r.get_json()["expense"]["amount"] == "800.00"
    assert add_expense(client, owner_a, pid, amount="0").status_code == 422
    assert add_expense(client, owner_a, pid, category="fun").status_code == 422
    listing = client.get("/api/expenses", headers=owner_a).get_json()
    assert listing["total"] == 1 and listing["total_amount"] == "800.00"
    eid = r.get_json()["expense"]["id"]
    up = client.patch(f"/api/expenses/{eid}", headers=owner_a, json={"amount": "850", "note": "Corrected"})
    assert up.status_code == 200 and up.get_json()["expense"]["amount"] == "850.00"


def test_expense_unit_must_belong_to_property(client, owner_a, clock):
    t1 = new_tenancy(client, owner_a, n=1)
    t2 = new_tenancy(client, owner_a, n=2)
    pid1 = property_id_of(client, owner_a, t1)
    other_unit = unit_of(client, owner_a, t2)
    r = add_expense(client, owner_a, pid1, unit_id=other_unit)
    assert r.status_code == 422


def test_repair_cost_expense_is_locked_for_direct_edit(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    req = raise_request(client, owner_a, unit_of(client, owner_a, tid))
    client.patch(f"/api/maintenance/{req['id']}", headers=owner_a, json={"cost": "500"})
    exp = client.get("/api/expenses", headers=owner_a).get_json()["items"][0]
    assert exp["is_from_repair"] is True
    assert client.patch(f"/api/expenses/{exp['id']}", headers=owner_a, json={"amount": "1"}).status_code == 409


def test_property_income_report_and_csv(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    pay(client, owner_a, tid, 5000, "2026-11-10")
    pid = property_id_of(client, owner_a, tid)
    add_expense(client, owner_a, pid, amount="800", spent_on="2026-11-12")
    add_expense(client, owner_a, pid, amount="200", spent_on="2026-10-01")  # outside the range below
    rep = client.get("/api/reports/property-income?from=2026-11&to=2026-11", headers=owner_a).get_json()
    assert rep["totals"] == {"collected": "5000.00", "expenses": "800.00", "net": "4200.00"}
    assert rep["rows"][0]["net"] == "4200.00"
    csv_res = client.get("/api/reports/property-income.csv?from=2026-11&to=2026-11", headers=owner_a)
    assert csv_res.mimetype == "text/csv"
    lines = csv_res.get_data(as_text=True).strip().splitlines()
    assert lines[0] == "Property,Rent collected,Expenses,Net" and lines[-1].startswith("TOTAL,5000.00,800.00,4200.00")


def test_report_range_is_validated(client, owner_a, clock):
    assert client.get("/api/reports/property-income?from=2026-11&to=2026-10", headers=owner_a).status_code == 422
    assert client.get("/api/reports/property-income?from=2026-13", headers=owner_a).status_code == 422
    assert client.get("/api/reports/property-income?from=2020-01&to=2026-12", headers=owner_a).status_code == 422


def test_arrears_report(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    pay(client, owner_a, tid, 5000, "2026-11-10")
    rows = client.get("/api/reports/arrears", headers=owner_a).get_json()["items"]
    assert len(rows) == 1 and rows[0]["owed"] == "7000.00" and rows[0]["max_days_overdue"] == 10
    csv_text = client.get("/api/reports/arrears.csv", headers=owner_a).get_data(as_text=True)
    assert "Tenant,Phone,Property,Unit,Amount owed" in csv_text and "7000.00" in csv_text


def test_reports_and_expenses_are_private(client, owner_a, owner_b, clock):
    tid = new_tenancy(client, owner_a)
    pid = property_id_of(client, owner_a, tid)
    e = add_expense(client, owner_a, pid).get_json()["expense"]
    assert client.get("/api/expenses", headers=owner_b).get_json()["total"] == 0
    assert add_expense(client, owner_b, pid).status_code == 404
    assert client.patch(f"/api/expenses/{e['id']}", headers=owner_b, json={"amount": "1"}).status_code == 404
    assert client.get("/api/reports/arrears", headers=owner_b).get_json()["items"] == []
    rep = client.get("/api/reports/property-income?from=2026-11&to=2026-11", headers=owner_b).get_json()
    assert rep["totals"]["expenses"] == "0.00"


def test_csv_neutralises_formula_injection(client, owner_a, clock):
    client.post("/api/properties", headers=owner_a, json={"name": "=HYPERLINK(\"x\")", "address_line": "1 Road", "city": "Coimbatore",
                "state": "TN", "pincode": "641001", "property_type": "house", "units": [{"label": "A", "monthly_rent": "100"}]})
    text = client.get("/api/reports/property-income.csv?from=2026-11&to=2026-11", headers=owner_a).get_data(as_text=True)
    assert "'=HYPERLINK" in text


# ---- activity log ---------------------------------------------------------------------------
def test_activity_shows_only_my_changes(client, owner_a, owner_b, clock):
    tid = new_tenancy(client, owner_a)
    pay(client, owner_a, tid, 100, "2026-11-10")
    a_actions = [a["action"] for a in client.get("/api/activity", headers=owner_a).get_json()["items"]]
    assert "payment.create" in a_actions and "tenancy.move_in" in a_actions
    assert client.get("/api/activity", headers=owner_b).get_json()["total"] == 0


def test_admin_sees_all_activity(client, app, owner_a, clock):
    new_tenancy(client, owner_a)
    make_user(app, "admin@example.com", role="admin")
    ah = auth_headers(client, "admin@example.com")
    r = client.get("/api/admin/audit?action=tenancy", headers=ah).get_json()
    assert r["total"] >= 1 and all("password" not in str(i).lower() for i in r["items"])
    assert client.get("/api/admin/audit", headers=owner_a).status_code == 403


# ---- notifications ---------------------------------------------------------------------------
def test_payment_notifies_tenant_and_emails_them(client, owner_a, clock, emails):
    tid = new_tenancy(client, owner_a)
    th = tenant_login(client, owner_a, "Tenant 1", "t1@example.com")
    pay(client, owner_a, tid, 5000, "2026-11-10")
    d = client.get("/api/notifications", headers=th).get_json()
    assert d["unread_count"] == 1 and "₹5,000.00" in d["items"][0]["message"]
    assert any(to == "t1@example.com" and subject == "Payment received" for to, subject, _ in emails)


def test_notifications_read_and_privacy(client, owner_a, owner_b, clock):
    tid = new_tenancy(client, owner_a)
    th = tenant_login(client, owner_a, "Tenant 1", "t1@example.com")
    pay(client, owner_a, tid, 100, "2026-11-10")
    note = client.get("/api/notifications", headers=th).get_json()["items"][0]
    assert client.post(f"/api/notifications/{note['id']}/read", headers=owner_b).status_code == 404
    assert client.post(f"/api/notifications/{note['id']}/read", headers=th).status_code == 200
    assert client.get("/api/notifications", headers=th).get_json()["unread_count"] == 0
    pay(client, owner_a, tid, 100, "2026-11-11")
    assert client.get("/api/notifications", headers=th).get_json()["unread_count"] == 1
    client.post("/api/notifications/read-all", headers=th)
    assert client.get("/api/notifications", headers=th).get_json()["unread_count"] == 0


def test_repair_report_notifies_owner(client, owner_a, clock, emails):
    tid = new_tenancy(client, owner_a)
    th = tenant_login(client, owner_a, "Tenant 1", "t1@example.com")
    client.post("/api/portal/maintenance", headers=th, json={"category": "plumbing", "title": "Bathroom tap",
                "description": "The tap has stopped working."})
    d = client.get("/api/notifications", headers=owner_a).get_json()
    assert d["unread_count"] == 1 and "Bathroom tap" in d["items"][0]["message"]


def test_owner_status_change_notifies_the_tenant(client, owner_a, clock):
    tid = new_tenancy(client, owner_a)
    th = tenant_login(client, owner_a, "Tenant 1", "t1@example.com")
    rid = client.post("/api/portal/maintenance", headers=th, json={"category": "plumbing", "title": "Geyser",
                      "description": "The geyser is not heating."}).get_json()["request"]["id"]
    v = vendor(client, owner_a)
    client.post(f"/api/maintenance/{rid}/assign", headers=owner_a, json={"vendor_id": v["id"]})
    msgs = [n["message"] for n in client.get("/api/notifications", headers=th).get_json()["items"]]
    assert any("assigned" in m for m in msgs)


# ---- the daily job ---------------------------------------------------------------------------
def test_job_needs_the_token(client, owner_a, clock, job_token):
    assert client.post("/api/jobs/daily").status_code == 404
    assert client.post("/api/jobs/daily", headers={"X-Job-Token": "nope"}).status_code == 404
    assert client.post("/api/jobs/daily", headers=JOB).status_code == 200


def test_rent_reminder_goes_out_exactly_three_days_before_due(client, owner_a, clock, job_token):
    tid = new_tenancy(client, owner_a)
    th = tenant_login(client, owner_a, "Tenant 1", "t1@example.com")
    clock(date(2026, 12, 2))  # the December charge is due 5 Dec
    first = client.post("/api/jobs/daily", headers=JOB).get_json()
    assert first["rent_reminders"] == 1
    again = client.post("/api/jobs/daily", headers=JOB).get_json()
    assert again["rent_reminders"] == 1  # counted as attempted
    tenant_inbox = client.get("/api/notifications", headers=th).get_json()
    assert sum(1 for n in tenant_inbox["items"] if n["kind"] == "rent_due") == 1  # the second run added nothing new


def test_overdue_alerts_once_per_threshold(client, owner_a, clock, job_token):
    new_tenancy(client, owner_a)
    clock(date(2026, 11, 12))  # November charge due 5 Nov: 7 days overdue
    first = client.post("/api/jobs/daily", headers=JOB).get_json()
    assert first["overdue_alerts"] == 1
    second = client.post("/api/jobs/daily", headers=JOB).get_json()
    assert second["overdue_alerts"] == 0
    notes = client.get("/api/notifications", headers=owner_a).get_json()["items"]
    assert any(n["kind"] == "overdue" and "7 days overdue" in n["message"] for n in notes)


def test_paid_rent_produces_no_overdue_alert(client, owner_a, clock, job_token):
    tid = new_tenancy(client, owner_a)
    pay(client, owner_a, tid, 12000, "2026-11-04")
    clock(date(2026, 11, 12))
    assert client.post("/api/jobs/daily", headers=JOB).get_json()["overdue_alerts"] == 0


def test_expiry_warning_at_sixty_thirty_and_seven_days(client, owner_a, clock, job_token):
    new_tenancy(client, owner_a)  # agreement ends 31 Dec 2027
    clock(date(2027, 11, 1))  # 60 days left
    assert client.post("/api/jobs/daily", headers=JOB).get_json()["expiry_alerts"] == 1
    clock(date(2027, 11, 2))
    assert client.post("/api/jobs/daily", headers=JOB).get_json()["expiry_alerts"] == 0  # not a threshold day
    clock(date(2027, 12, 1))  # 30 days left
    assert client.post("/api/jobs/daily", headers=JOB).get_json()["expiry_alerts"] == 1


def test_job_creates_due_rent_without_anyone_opening_the_app(client, owner_a, clock, job_token):
    new_tenancy(client, owner_a)
    clock(date(2027, 1, 20))
    res = client.post("/api/jobs/daily", headers=JOB).get_json()
    assert res["charges_created"] == 2  # December and January
