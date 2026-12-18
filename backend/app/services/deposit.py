"""Security deposit ledger.

Every movement is a row in deposit_transactions, and nothing is edited or deleted:
- received  (final)   money the owner holds from the tenant, at move-in or a top-up
- deduction (proposed -> approved | rejected | disputed)  money the owner keeps for unpaid rent, damage...
- refund    (final)   money returned to the tenant

Held = received - approved deductions - refunds.
Only approved deductions reduce the amount held. Proposed or disputed deductions are shown but not applied.
A refund cannot exceed what is held, and cannot be paid while any deduction is still proposed or disputed.
"""
from decimal import Decimal

from sqlalchemy import func

from ..errors import ApiError, Conflict
from ..extensions import db
from ..models import DepositTransaction, Tenancy
from . import ledger

ZERO = Decimal("0.00")
OPEN_DEDUCTIONS = ("proposed", "disputed")
RENT_REASON = "Unpaid rent and charges"


def _sum(tenancy_id, kind, status):
    return Decimal(db.session.query(func.coalesce(func.sum(DepositTransaction.amount), 0))
                   .filter(DepositTransaction.tenancy_id == tenancy_id, DepositTransaction.kind == kind,
                           DepositTransaction.status == status).scalar())


def summary(tenancy):
    received = _sum(tenancy.id, "received", "final")
    approved = _sum(tenancy.id, "deduction", "approved")
    refunded = _sum(tenancy.id, "refund", "final")
    pending_rows = (db.session.query(DepositTransaction.amount, DepositTransaction.reason)
                    .filter(DepositTransaction.tenancy_id == tenancy.id, DepositTransaction.kind == "deduction",
                            DepositTransaction.status.in_(OPEN_DEDUCTIONS)).all())
    pending = sum((Decimal(a) for a, _ in pending_rows), ZERO)
    pending_rent = sum((Decimal(a) for a, r in pending_rows if (r or "").startswith(RENT_REASON)), ZERO)
    held = received - approved - refunded
    outstanding = ledger.tenancy_balance(tenancy.id)["outstanding"]
    # A proposed rent deduction already stands for part of the outstanding rent, so it is counted once.
    rent_not_yet_proposed = max(outstanding - pending_rent, ZERO)
    suggested = max(held - pending - rent_not_yet_proposed, ZERO)
    return {
        "received": received.quantize(Decimal("0.01")), "approved_deductions": approved.quantize(Decimal("0.01")),
        "pending_deductions": Decimal(pending).quantize(Decimal("0.01")), "refunded": refunded.quantize(Decimal("0.01")),
        "held": held.quantize(Decimal("0.01")), "outstanding_rent": outstanding,
        "suggested_refund": suggested.quantize(Decimal("0.01")),
        "can_refund": tenancy.status == "ended" and pending == 0 and held > 0,
    }


def propose_deduction(tenancy, actor_id, amount, reason):
    if tenancy.move_out_date is None:
        raise Conflict("Deductions can be proposed once the tenancy has ended.")
    tx = DepositTransaction(owner_id=tenancy.owner_id, tenancy_id=tenancy.id, kind="deduction", status="proposed",
                            amount=amount, reason=reason, created_by=actor_id)
    db.session.add(tx)
    db.session.flush()
    return tx


def add_received(tenancy, actor_id, amount, reason):
    tx = DepositTransaction(owner_id=tenancy.owner_id, tenancy_id=tenancy.id, kind="received", status="final",
                            amount=amount, reason=reason, created_by=actor_id)
    db.session.add(tx)
    db.session.flush()
    return tx


def propose_outstanding_rent(tenancy, actor_id):
    owed = ledger.tenancy_balance(tenancy.id)["outstanding"]
    if owed <= 0:
        raise Conflict("No rent or charges are outstanding, so there is nothing to deduct.")
    return propose_deduction(tenancy, actor_id, owed, RENT_REASON)


def resolve(tx, actor_id, decision, note):
    """Approve or reject a proposed/disputed deduction. An approved deduction for unpaid rent is
    recorded as a payment (method 'deposit') so the rent ledger and the deposit stay in step."""
    if tx.kind != "deduction" or tx.status not in OPEN_DEDUCTIONS:
        raise Conflict("Only a proposed or disputed deduction can be resolved.")
    if decision == "approve":
        tenancy = db.session.get(Tenancy, tx.tenancy_id)
        s = summary(tenancy)
        # the approved deduction must still fit in what is held (this one is not yet counted as approved)
        if tx.amount > s["held"]:
            raise Conflict(f"Only {s['held']} is held. This deduction is larger than the deposit.")
        tx.status = "approved"
        if tx.reason.startswith(RENT_REASON):
            _settle_rent_from_deposit(tx, actor_id)
    else:
        tx.status = "rejected"
    if note:
        tx.reason = f"{tx.reason} | Decision: {note}"
    db.session.flush()


def _settle_rent_from_deposit(tx, actor_id):
    from .. import utils
    tenancy = db.session.get(Tenancy, tx.tenancy_id)
    today = utils.today_ist()
    return ledger.record_payment(tenancy.owner_id, actor_id, tenancy, tx.amount, today, "deposit",
                                 f"Deposit adjustment #{tx.id}", None, today)


def dispute(tx, reason):
    if tx.kind != "deduction" or tx.status != "proposed":
        raise Conflict("Only a proposed deduction can be disputed.")
    tx.status = "disputed"
    tx.reason = f"{tx.reason} | Tenant dispute: {reason}"
    db.session.flush()


def refund(tenancy, actor_id, amount, reason):
    if tenancy.status != "ended":
        raise Conflict("The deposit can be refunded after the tenancy has ended.")
    s = summary(tenancy)
    if s["pending_deductions"] > 0:
        raise Conflict("Resolve the proposed or disputed deductions before refunding.")
    if amount > s["held"]:
        raise ApiError(422, "validation_error", f"Only {s['held']} is held for this tenancy.",
                       {"amount": [f"Only {s['held']} is held for this tenancy."]})
    tx = DepositTransaction(owner_id=tenancy.owner_id, tenancy_id=tenancy.id, kind="refund", status="final",
                            amount=amount, reason=reason, created_by=actor_id)
    db.session.add(tx)
    db.session.flush()
    return tx
