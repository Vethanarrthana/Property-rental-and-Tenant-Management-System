"""Rent ledger rules.

Model
- A *charge* is something owed (monthly rent, late fee, utility, other). Charges are never edited or deleted;
  a mistaken or waived charge is voided with a reason.
- A *payment* is money received. Payments are never edited or deleted; a mistaken payment is voided.
- An *allocation* says how much of a payment covers which charge. Payments cover the oldest unpaid
  charge first (or a chosen charge first), so partial payments, arrears and advance payments all work.
- Outstanding = charges (not void) minus allocations from payments (not void).
  Credit = payments (not void) not yet applied to any charge, e.g. rent paid in advance.

Everything here runs inside the caller's transaction and is safe to run twice (idempotent).
"""
from calendar import monthrange
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from ..errors import ApiError, Conflict
from ..extensions import db
from ..models import (PaymentAllocation, RentalAgreement, RentCharge, RentPayment, Tenancy, User, utcnow)

# Charges the system voided itself (date changes) may be regenerated later; one the owner waived stays void.
SYSTEM_VOID = ("Rent tracking starts", "Adjusted", "Tenancy ended")
ZERO = Decimal("0.00")
CENT = Decimal("0.01")


def q(x) -> Decimal:
    return Decimal(x).quantize(CENT, ROUND_HALF_UP)


# ---- month helpers ---------------------------------------------------------
def month_start(d: date) -> date:
    return d.replace(day=1)


def month_end(d: date) -> date:
    return d.replace(day=monthrange(d.year, d.month)[1])


def next_month(d: date) -> date:
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def effective_start(tenancy) -> date:
    return max(tenancy.billing_start_date or tenancy.move_in_date, tenancy.move_in_date)


def agreement_for(agreements, on_date):
    """The agreement in force on a date: the latest one that started on or before it
    (a tenant who stays on after expiry keeps paying the last agreed rent)."""
    chosen = None
    for a in agreements:  # sorted by start_date
        if a.start_date <= on_date:
            chosen = a
    return chosen or (agreements[0] if agreements else None)


# ---- what should be charged for a month -----------------------------------
def expected_charge(tenancy, agreements, month):
    """(amount, due_date, description) for a month, or None if nothing is due.
    The first and last months are charged by days when the stay does not cover the whole month."""
    occ_from = max(effective_start(tenancy), month)
    occ_to = month_end(month)
    if tenancy.move_out_date:
        occ_to = min(occ_to, tenancy.move_out_date)
    if occ_from > occ_to:
        return None
    ag = agreement_for(agreements, occ_from)
    if ag is None:
        return None
    days = (occ_to - occ_from).days + 1
    days_in_month = monthrange(month.year, month.month)[1]
    amount = q(ag.monthly_rent) if days == days_in_month else q(ag.monthly_rent * days / days_in_month)
    if amount <= 0:
        return None
    due = max(date(month.year, month.month, ag.rent_due_day), occ_from)
    desc = f"Rent for {month.strftime('%b %Y')}" + (f" ({days} of {days_in_month} days)" if days != days_in_month else "")
    return amount, due, desc


def _agreements(tenancy_id):
    return (RentalAgreement.query.filter_by(tenancy_id=tenancy_id)
            .order_by(RentalAgreement.start_date, RentalAgreement.id).all())


def agreements_for(tenancy_ids):
    """tenancy_id -> its agreements (oldest first), in one query."""
    out = {t: [] for t in tenancy_ids}
    if not tenancy_ids:
        return out
    rows = (RentalAgreement.query.filter(RentalAgreement.tenancy_id.in_(list(tenancy_ids)))
            .order_by(RentalAgreement.start_date, RentalAgreement.id).all())
    for a in rows:
        out[a.tenancy_id].append(a)
    return out


# ---- balances ----------------------------------------------------------------
def paid_by_charge(charge_ids):
    if not charge_ids:
        return {}
    rows = (db.session.query(PaymentAllocation.charge_id, func.sum(PaymentAllocation.amount))
            .join(RentPayment, RentPayment.id == PaymentAllocation.payment_id)
            .filter(PaymentAllocation.charge_id.in_(charge_ids), RentPayment.is_void.is_(False))
            .group_by(PaymentAllocation.charge_id).all())
    return {cid: Decimal(total) for cid, total in rows}


def allocated_by_payment(payment_ids):
    if not payment_ids:
        return {}
    rows = (db.session.query(PaymentAllocation.payment_id, func.sum(PaymentAllocation.amount))
            .join(RentCharge, RentCharge.id == PaymentAllocation.charge_id)
            .filter(PaymentAllocation.payment_id.in_(payment_ids), RentCharge.is_void.is_(False))
            .group_by(PaymentAllocation.payment_id).all())
    return {pid: Decimal(total) for pid, total in rows}


def tenancy_balance(tenancy_id):
    charges = RentCharge.query.filter_by(tenancy_id=tenancy_id, is_void=False).all()
    paid = paid_by_charge([c.id for c in charges])
    charged = sum((c.amount for c in charges), ZERO)
    applied = sum(paid.values(), ZERO)
    payments_total = (db.session.query(func.coalesce(func.sum(RentPayment.amount), 0))
                      .filter(RentPayment.tenancy_id == tenancy_id, RentPayment.is_void.is_(False)).scalar())
    return {"charged": q(charged), "paid": q(applied), "outstanding": q(charged - applied),
            "credit": q(Decimal(payments_total) - applied)}


def allocate_open_credit(tenancy_id):
    """Apply any unapplied payment money to the oldest unpaid charges."""
    charges = (RentCharge.query.filter_by(tenancy_id=tenancy_id, is_void=False)
               .order_by(RentCharge.due_date, RentCharge.id).all())
    paid = paid_by_charge([c.id for c in charges])
    open_ = [[c, c.amount - paid.get(c.id, ZERO)] for c in charges if c.amount - paid.get(c.id, ZERO) > 0]
    if not open_:
        return
    payments = (RentPayment.query.filter_by(tenancy_id=tenancy_id, is_void=False)
                .order_by(RentPayment.paid_on, RentPayment.id).all())
    applied = allocated_by_payment([p.id for p in payments])
    for p in payments:
        remaining = p.amount - applied.get(p.id, ZERO)
        while remaining > 0 and open_:
            charge, need = open_[0]
            take = min(remaining, need)
            row = PaymentAllocation.query.filter_by(payment_id=p.id, charge_id=charge.id).first()
            if row:
                row.amount += take
            else:
                db.session.add(PaymentAllocation(payment_id=p.id, charge_id=charge.id, amount=take))
            remaining -= take
            need -= take
            if need <= 0:
                open_.pop(0)
            else:
                open_[0][1] = need
    db.session.flush()


# ---- generating monthly rent ---------------------------------------------------
def _insert_charge(owner_id, tenancy_id, month, charge_type, amount, due, desc):
    try:
        with db.session.begin_nested():
            db.session.add(RentCharge(owner_id=owner_id, tenancy_id=tenancy_id, period_month=month,
                                      charge_type=charge_type, amount=amount, due_date=due, description=desc))
            db.session.flush()
        return True
    except IntegrityError:
        return False  # another request created it first; the unique index kept it to one


def _is_blocking(void, reason):
    """A rent charge blocks regeneration unless it was voided by the system itself."""
    return not void or not (reason or "").startswith(SYSTEM_VOID)


def ensure_charges(tenancy, today, agreements=None, existing=None):
    """Create any missing monthly rent charges up to the current month (or the move-out month).
    A month that already has a charge is never created again, and neither is one the owner waived.
    `agreements` and `existing` can be passed in when many tenancies are processed together."""
    if agreements is None:
        agreements = _agreements(tenancy.id)
    if existing is None:
        existing = {m for m, void, reason in db.session.query(RentCharge.period_month, RentCharge.is_void, RentCharge.void_reason)
                    .filter_by(tenancy_id=tenancy.id, charge_type="rent").all() if _is_blocking(void, reason)}
    last = month_start(min(today, tenancy.move_out_date) if tenancy.move_out_date else today)
    month, created = month_start(effective_start(tenancy)), 0
    while month <= last:
        if month not in existing:
            spec = expected_charge(tenancy, agreements, month)
            if spec and _insert_charge(tenancy.owner_id, tenancy.id, month, "rent", *spec):
                created += 1
        month = next_month(month)
    if created:
        allocate_open_credit(tenancy.id)
    return created


def ensure_owner(owner_id, today):
    """Bring every tenancy of an owner up to date. Uses three queries however many tenancies there are,
    and only does more work for a tenancy that is actually missing a charge."""
    tenancies = Tenancy.query.filter_by(owner_id=owner_id).all()
    if not tenancies:
        return 0
    ids = [t.id for t in tenancies]
    agreements = agreements_for(ids)
    existing = {t: set() for t in ids}
    for tid, month, void, reason in (db.session.query(RentCharge.tenancy_id, RentCharge.period_month, RentCharge.is_void,
                                                      RentCharge.void_reason)
                                     .filter(RentCharge.tenancy_id.in_(ids), RentCharge.charge_type == "rent").all()):
        if _is_blocking(void, reason):
            existing[tid].add(month)
    return sum(ensure_charges(t, today, agreements[t.id], existing[t.id]) for t in tenancies)


# ---- voiding -------------------------------------------------------------------
def void_charge(charge, reason):
    if charge.is_void:
        raise Conflict("This charge is already void.")
    charge.is_void = True
    charge.void_reason = reason
    db.session.flush()
    allocate_open_credit(charge.tenancy_id)  # money that paid it goes to other open charges, or stays as credit


def void_payment(payment, reason):
    if payment.is_void:
        raise Conflict("This payment is already void.")
    payment.is_void = True
    payment.void_reason = reason
    payment.voided_at = utcnow()
    db.session.flush()
    allocate_open_credit(payment.tenancy_id)


# ---- payments ------------------------------------------------------------------
def next_receipt_number(owner_id, today):
    # serialise receipt numbering per owner so two simultaneous payments cannot get the same number
    db.session.query(User).filter(User.id == owner_id).with_for_update().one()
    prefix = f"R{owner_id}-{today.year}-"
    count = RentPayment.query.filter(RentPayment.owner_id == owner_id, RentPayment.receipt_number.like(prefix + "%")).count()
    return f"{prefix}{count + 1:05d}"


def record_payment(owner_id, actor_id, tenancy, amount, paid_on, method, reference, target_charge_id, today):
    if paid_on > today:
        raise ApiError(422, "validation_error", "Payment date cannot be in the future.",
                       {"paid_on": ["Payment date cannot be in the future."]})
    if paid_on < tenancy.move_in_date:
        raise ApiError(422, "validation_error", "Payment date is before the tenancy started.",
                       {"paid_on": ["Payment date is before the tenancy started."]})
    target = None
    if target_charge_id is not None:
        target = RentCharge.query.filter_by(id=target_charge_id, tenancy_id=tenancy.id, owner_id=owner_id).first()
        if target is None or target.is_void:
            raise ApiError(422, "validation_error", "That charge is not available for this tenancy.",
                           {"charge_id": ["That charge is not available for this tenancy."]})
    payment = RentPayment(owner_id=owner_id, tenancy_id=tenancy.id, amount=amount, paid_on=paid_on, method=method,
                          reference=reference, recorded_by=actor_id,
                          receipt_number=next_receipt_number(owner_id, today))
    db.session.add(payment)
    db.session.flush()
    if target is not None:
        outstanding = target.amount - paid_by_charge([target.id]).get(target.id, ZERO)
        take = min(amount, outstanding)
        if take > 0:
            db.session.add(PaymentAllocation(payment_id=payment.id, charge_id=target.id, amount=take))
            db.session.flush()
    allocate_open_credit(tenancy.id)
    return payment


# ---- late fees and manual charges ------------------------------------------------
def charge_outstanding(charge):
    return charge.amount - paid_by_charge([charge.id]).get(charge.id, ZERO)


def accrued_late_fee(charge, agreements, outstanding, has_fee, today):
    """Late fee earned so far on an unpaid rent charge: per-day fee for each day past the grace period."""
    if charge.charge_type != "rent" or charge.is_void or outstanding <= 0 or has_fee:
        return ZERO
    ag = agreement_for(agreements, charge.period_month)
    if ag is None or ag.late_fee_per_day <= 0:
        return ZERO
    days_late = (today - charge.due_date).days - ag.grace_days
    return q(ag.late_fee_per_day * days_late) if days_late > 0 else ZERO


def apply_late_fee(charge, today):
    if charge.charge_type != "rent" or charge.is_void:
        raise Conflict("Late fees apply to rent charges only.")
    if RentCharge.query.filter_by(tenancy_id=charge.tenancy_id, period_month=charge.period_month,
                                  charge_type="late_fee", is_void=False).first():
        raise Conflict("A late fee has already been added for this month. Void it first to add a new one.")
    fee = accrued_late_fee(charge, _agreements(charge.tenancy_id), charge_outstanding(charge), False, today)
    if fee <= 0:
        raise Conflict("No late fee is due yet. Check the grace period and late-fee amount in the agreement.")
    days = (today - charge.due_date).days
    new = RentCharge(owner_id=charge.owner_id, tenancy_id=charge.tenancy_id, period_month=charge.period_month,
                     charge_type="late_fee", amount=fee, due_date=today,
                     description=f"Late fee for {charge.period_month.strftime('%b %Y')} rent ({days} days late)")
    db.session.add(new)
    db.session.flush()
    allocate_open_credit(charge.tenancy_id)
    return new


def add_manual_charge(owner_id, tenancy, charge_type, amount, due_date, description):
    charge = RentCharge(owner_id=owner_id, tenancy_id=tenancy.id, period_month=month_start(due_date),
                        charge_type=charge_type, amount=amount, due_date=due_date, description=description)
    db.session.add(charge)
    db.session.flush()
    allocate_open_credit(tenancy.id)
    return charge


# ---- keeping charges right when dates change -----------------------------------------
def _reprice_month(tenancy, month, today, reason):
    """If the rent charge for a month no longer matches what is due, void it and issue the right one.
    Payments already allocated are re-applied automatically."""
    if month > month_start(today):
        return
    current = RentCharge.query.filter_by(tenancy_id=tenancy.id, charge_type="rent", period_month=month,
                                         is_void=False).first()
    if current is None:
        return
    spec = expected_charge(tenancy, _agreements(tenancy.id), month)
    if spec and current.amount == spec[0] and current.due_date == spec[1]:
        return
    current.is_void, current.void_reason = True, reason
    db.session.flush()
    if spec:
        _insert_charge(tenancy.owner_id, tenancy.id, month, "rent", *spec)


def on_move_out(tenancy, today):
    """After a tenancy ends: charge the last month by days and cancel any later months."""
    last = month_start(tenancy.move_out_date)
    for c in RentCharge.query.filter(RentCharge.tenancy_id == tenancy.id, RentCharge.charge_type == "rent",
                                     RentCharge.is_void.is_(False), RentCharge.period_month > last).all():
        c.is_void, c.void_reason = True, "Tenancy ended"
    db.session.flush()
    _reprice_month(tenancy, last, today, f"Adjusted for move-out on {tenancy.move_out_date.strftime('%d %b %Y')}")
    ensure_charges(tenancy, today)
    allocate_open_credit(tenancy.id)


def set_rent_start(tenancy, new_start, today):
    if new_start < tenancy.move_in_date:
        raise ApiError(422, "validation_error", "Rent cannot start before the move-in date.",
                       {"rent_start_date": ["Rent cannot start before the move-in date."]})
    if tenancy.move_out_date and new_start > tenancy.move_out_date:
        raise ApiError(422, "validation_error", "Rent cannot start after the move-out date.",
                       {"rent_start_date": ["Rent cannot start after the move-out date."]})
    tenancy.billing_start_date = new_start
    first = month_start(new_start)
    for c in RentCharge.query.filter(RentCharge.tenancy_id == tenancy.id, RentCharge.charge_type == "rent",
                                     RentCharge.is_void.is_(False), RentCharge.period_month < first).all():
        c.is_void, c.void_reason = True, f"Rent tracking starts from {new_start.strftime('%d %b %Y')}"
    db.session.flush()
    _reprice_month(tenancy, first, today, f"Adjusted: rent starts from {new_start.strftime('%d %b %Y')}")
    ensure_charges(tenancy, today)
    allocate_open_credit(tenancy.id)
