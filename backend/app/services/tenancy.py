"""Business rules for moving tenants in and out and for agreement renewal.
Routes stay thin; every state change happens here, inside the caller's transaction."""
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from .. import utils
from ..errors import ApiError, Conflict
from ..extensions import db
from ..models import DepositTransaction, RentalAgreement, Tenancy

TWO_PLACES = Decimal("0.01")


def start_tenancy(owner_id, actor_id, unit, tenant, move_in_date, terms, deposit_received, rent_start_date=None):
    if unit.is_archived:
        raise Conflict("This unit is archived.")
    if unit.status == "occupied":
        raise Conflict("This unit already has a tenant. End that tenancy first.")
    if unit.status == "maintenance":
        raise Conflict("This unit is under maintenance. Mark it available before assigning a tenant.")
    if tenant.is_archived:
        raise Conflict("This tenant is archived. Restore them first.")

    tenancy = Tenancy(owner_id=owner_id, unit_id=unit.id, tenant_id=tenant.id,
                      move_in_date=move_in_date, billing_start_date=rent_start_date, status="active")
    db.session.add(tenancy)
    db.session.flush()

    agreement = RentalAgreement(owner_id=owner_id, tenancy_id=tenancy.id, start_date=move_in_date,
                                status="active", **terms)
    db.session.add(agreement)

    if deposit_received > 0:
        db.session.add(DepositTransaction(
            owner_id=owner_id, tenancy_id=tenancy.id, kind="received", status="final",
            amount=deposit_received, reason="Security deposit received at move-in", created_by=actor_id))

    unit.status = "occupied"
    db.session.flush()
    return tenancy, agreement


def end_tenancy(tenancy, unit, move_out_date):
    if tenancy.status != "active":
        raise Conflict("This tenancy has already ended.")
    if move_out_date < tenancy.move_in_date:
        raise ApiError(422, "validation_error", "Move-out cannot be before move-in.",
                       {"move_out_date": ["Move-out cannot be before move-in."]})
    if move_out_date > utils.today_ist():
        raise ApiError(422, "validation_error", "Move-out date cannot be in the future.",
                       {"move_out_date": ["Move-out date cannot be in the future."]})
    tenancy.status = "ended"
    tenancy.move_out_date = move_out_date
    unit.status = "available"
    current = RentalAgreement.query.filter_by(tenancy_id=tenancy.id, status="active").first()
    if current:
        current.status = "expired" if move_out_date >= current.end_date else "terminated"
    return current


def renew_agreement(old, tenancy, data):
    if tenancy.status != "active":
        raise Conflict("Only an active tenancy can be renewed.")
    if old.status != "active":
        raise Conflict("Only the current agreement can be renewed.")

    start = data.get("start_date") or old.end_date + timedelta(days=1)
    end = data["end_date"]
    if start <= old.start_date:
        raise ApiError(422, "validation_error", "The new term must start after the current one started.",
                       {"start_date": ["The new term must start after the current one started."]})
    if end <= start:
        raise ApiError(422, "validation_error", "End date must be after the start date.",
                       {"end_date": ["End date must be after the start date."]})

    rent = data.get("monthly_rent")
    if rent is None:
        rent = (old.monthly_rent * (1 + old.escalation_percent / 100)).quantize(TWO_PLACES, ROUND_HALF_UP)

    old.status = "renewed"
    db.session.flush()  # free the 'one active agreement' slot before inserting the new one
    new = RentalAgreement(
        owner_id=old.owner_id, tenancy_id=old.tenancy_id, start_date=start, end_date=end,
        monthly_rent=rent,
        security_deposit=data.get("security_deposit", old.security_deposit),
        rent_due_day=data.get("rent_due_day", old.rent_due_day),
        notice_period_days=data.get("notice_period_days", old.notice_period_days),
        escalation_percent=data.get("escalation_percent", old.escalation_percent),
        late_fee_per_day=data.get("late_fee_per_day", old.late_fee_per_day),
        grace_days=data.get("grace_days", old.grace_days),
        notes=data.get("notes", old.notes),
        status="active", renewed_from_id=old.id,
    )
    db.session.add(new)
    db.session.flush()
    return new
