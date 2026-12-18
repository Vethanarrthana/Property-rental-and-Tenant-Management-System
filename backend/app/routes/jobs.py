"""The daily job. Run it once a day from a scheduler (Render cron, GitHub Actions) with the X-Job-Token header.

It does, in order:
1. creates any rent charges that have come due (idempotent)
2. sends rent reminders 3 days before a due date
3. flags overdue rent to the owner and tenant on days 1, 7, 14 and 30 after the due date
4. warns owners about agreements ending in 60, 30 and 7 days
Every reminder is recorded, so running the job twice in a day sends nothing new."""
import hmac
import os

from flask import Blueprint, jsonify, request

from .. import utils
from ..errors import NotFound
from ..extensions import db
from ..models import Property, RentalAgreement, RentCharge, Tenancy, Tenant, Unit
from ..services import ledger
from ..services.notify import notify, notify_tenant

bp = Blueprint("jobs", __name__, url_prefix="/api/jobs")

OVERDUE_DAYS = (1, 7, 14, 30)
EXPIRY_DAYS = (60, 30, 7)
REMINDER_LEAD = 3


def _check_token():
    expected = os.getenv("JOB_TOKEN", "")
    given = request.headers.get("X-Job-Token", "")
    if not expected or not hmac.compare_digest(expected, given):
        raise NotFound("Resource")


def _money(v):
    return f"₹{v:,.2f}"


@bp.post("/daily")
def daily():
    _check_token()
    today = utils.today_ist()
    counts = {"charges_created": 0, "rent_reminders": 0, "overdue_alerts": 0, "expiry_alerts": 0}

    for (owner_id,) in db.session.query(Tenancy.owner_id).distinct().all():
        counts["charges_created"] += ledger.ensure_owner(owner_id, today)
    db.session.commit()

    # ---- rent: reminders and overdue ----------------------------------------
    rent = (db.session.query(RentCharge, Tenancy, Tenant, Unit, Property)
            .join(Tenancy, Tenancy.id == RentCharge.tenancy_id).join(Tenant, Tenant.id == Tenancy.tenant_id)
            .join(Unit, Unit.id == Tenancy.unit_id).join(Property, Property.id == Unit.property_id)
            .filter(RentCharge.is_void.is_(False), RentCharge.charge_type == "rent").all())
    paid = ledger.paid_by_charge([row[0].id for row in rent])
    for c, tenancy, tenant, unit, prop in rent:  # ended tenancies can still owe rent, so they are reminded too
        owed = c.amount - paid.get(c.id, 0)
        if owed <= 0:
            continue
        where = f"{unit.label}, {prop.name}"
        days_to_due = (c.due_date - today).days
        if days_to_due == REMINDER_LEAD and (tenant.user_id or tenant.email):
            msg = f"Rent of {_money(owed)} for {where} is due on {c.due_date.strftime('%d %b %Y')}."
            notify_tenant(tenant, "rent_due", msg, "/my-home", f"rent-due:{c.id}", "Rent due soon")
            counts["rent_reminders"] += 1
        days_late = (today - c.due_date).days
        if days_late in OVERDUE_DAYS:
            msg = f"{tenant.full_name}: {_money(owed)} unpaid for {where}, {days_late} days overdue."
            if notify(tenancy.owner_id, "overdue", msg, "/rent", f"overdue-owner:{c.id}:{days_late}", "Rent overdue"):
                counts["overdue_alerts"] += 1
            notify_tenant(tenant, "overdue", f"Your rent of {_money(owed)} for {where} is {days_late} days overdue. "
                          "Please pay as soon as you can.", "/my-home", f"overdue-tenant:{c.id}:{days_late}", "Rent overdue")

    # ---- agreements ending soon ----------------------------------------------
    ending = (db.session.query(RentalAgreement, Tenancy, Tenant)
              .join(Tenancy, Tenancy.id == RentalAgreement.tenancy_id).join(Tenant, Tenant.id == Tenancy.tenant_id)
              .filter(RentalAgreement.status == "active", Tenancy.status == "active").all())
    for a, tenancy, tenant in ending:
        left = (a.end_date - today).days
        if left in EXPIRY_DAYS:
            msg = f"The agreement for {tenant.full_name} ends in {left} days ({a.end_date.strftime('%d %b %Y')})."
            if notify(a.owner_id, "agreement_expiring", msg, f"/tenancies/{tenancy.id}",
                      f"expiry:{a.id}:{left}", "Agreement ending soon"):
                counts["expiry_alerts"] += 1
    db.session.commit()
    return jsonify(counts)
