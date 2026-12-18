import csv
import hmac
import io
import os
from datetime import date
from decimal import Decimal

from flask import Blueprint, Response, g, jsonify, request

from .. import utils
from ..errors import ApiError, NotFound
from ..extensions import db
from ..models import PaymentAllocation, Property, RentCharge, RentPayment, Tenancy, Tenant, Unit, User
from ..schemas import ManualChargeSchema, PaymentSchema, RentStartSchema, VoidSchema
from ..security import audit, get_owned_or_404, owned, roles_required
from ..services import ledger
from ..services.notify import notify_tenant

bp = Blueprint("rent", __name__, url_prefix="/api")

ZERO = Decimal("0.00")


# ---- helpers ---------------------------------------------------------------
def _parse_month(value):
    if not value:
        return None
    try:
        y, m = value.split("-")
        return date(int(y), int(m), 1)
    except (ValueError, TypeError):
        raise ApiError(422, "validation_error", "Month must look like 2026-11.", {"month": ["Month must look like 2026-11."]})


def _context(tenancy_ids):
    """tenancy_id -> (tenant name, unit label, property name)."""
    if not tenancy_ids:
        return {}
    rows = (db.session.query(Tenancy.id, Tenant.full_name, Unit.label, Property.name)
            .join(Tenant, Tenant.id == Tenancy.tenant_id).join(Unit, Unit.id == Tenancy.unit_id)
            .join(Property, Property.id == Unit.property_id).filter(Tenancy.id.in_(tenancy_ids)).all())
    return {tid: (tn, ul, pn) for tid, tn, ul, pn in rows}


def charge_dicts(charges, today):
    paid = ledger.paid_by_charge([c.id for c in charges if not c.is_void])
    tids = {c.tenancy_id for c in charges}
    agreements = ledger.agreements_for(tids)
    ctx = _context(tids)
    fee_keys = {(c.tenancy_id, c.period_month) for c in charges if c.charge_type == "late_fee" and not c.is_void}
    if tids:  # late fees on charges outside this list still count
        fee_keys |= {(t, m) for t, m in db.session.query(RentCharge.tenancy_id, RentCharge.period_month)
                     .filter(RentCharge.tenancy_id.in_(tids), RentCharge.charge_type == "late_fee",
                             RentCharge.is_void.is_(False)).all()}
    out = []
    for c in charges:
        got = paid.get(c.id, ZERO)
        outstanding = ZERO if c.is_void else c.amount - got
        if c.is_void:
            status = "void"
        elif outstanding <= 0:
            status = "paid"
        elif got > 0:
            status = "partial"
        else:
            status = "unpaid"
        overdue = status in ("partial", "unpaid") and c.due_date < today
        tn, ul, pn = ctx.get(c.tenancy_id, ("", "", ""))
        fee = ledger.accrued_late_fee(c, agreements[c.tenancy_id], outstanding, (c.tenancy_id, c.period_month) in fee_keys, today)
        out.append({
            "id": c.id, "tenancy_id": c.tenancy_id, "period_month": c.period_month, "charge_type": c.charge_type,
            "description": c.description, "amount": c.amount, "due_date": c.due_date, "is_void": c.is_void,
            "void_reason": c.void_reason, "paid": got, "outstanding": outstanding, "status": status,
            "is_overdue": overdue, "days_overdue": (today - c.due_date).days if overdue else 0,
            "accrued_late_fee": fee, "tenant_name": tn, "unit_label": ul, "property_name": pn,
        })
    return out


def payment_dicts(payments):
    applied = ledger.allocated_by_payment([p.id for p in payments])
    ctx = _context({p.tenancy_id for p in payments})
    out = []
    for p in payments:
        tn, ul, pn = ctx.get(p.tenancy_id, ("", "", ""))
        got = applied.get(p.id, ZERO)
        out.append({
            "id": p.id, "tenancy_id": p.tenancy_id, "receipt_number": p.receipt_number, "amount": p.amount,
            "paid_on": p.paid_on, "method": p.method, "reference": p.reference, "is_void": p.is_void,
            "void_reason": p.void_reason, "tenant_name": tn, "unit_label": ul, "property_name": pn,
            "applied": got, "unapplied": ZERO if p.is_void else p.amount - got, "created_at": p.created_at,
        })
    return out


def ledger_payload(tenancy, today):
    charges = (RentCharge.query.filter_by(tenancy_id=tenancy.id)
               .order_by(RentCharge.due_date.desc(), RentCharge.id.desc()).all())
    payments = (RentPayment.query.filter_by(tenancy_id=tenancy.id)
                .order_by(RentPayment.paid_on.desc(), RentPayment.id.desc()).all())
    rows = charge_dicts(charges, today)
    live = [c for c in rows if not c["is_void"]]
    charged = sum((c["amount"] for c in live), ZERO)
    paid = sum((c["paid"] for c in live), ZERO)
    credit = sum((p.amount for p in payments if not p.is_void), ZERO) - paid
    balance = {"charged": ledger.q(charged), "paid": ledger.q(paid), "outstanding": ledger.q(charged - paid),
               "credit": ledger.q(credit)}  # same figures as ledger.tenancy_balance, without more queries
    return {"balance": balance, "charges": rows, "payments": payment_dicts(payments)}


def receipt_payload(payment):
    tenancy = db.session.get(Tenancy, payment.tenancy_id)
    unit = db.session.get(Unit, tenancy.unit_id)
    prop = db.session.get(Property, unit.property_id)
    tenant = db.session.get(Tenant, tenancy.tenant_id)
    owner = db.session.get(User, payment.owner_id)
    rows = (db.session.query(PaymentAllocation.amount, RentCharge.description)
            .join(RentCharge, RentCharge.id == PaymentAllocation.charge_id)
            .filter(PaymentAllocation.payment_id == payment.id, RentCharge.is_void.is_(False))
            .order_by(RentCharge.due_date, RentCharge.id).all())
    applied = sum((a for a, _ in rows), ZERO)
    return {
        "receipt_number": payment.receipt_number, "paid_on": payment.paid_on, "amount": payment.amount,
        "method": payment.method, "reference": payment.reference, "is_void": payment.is_void,
        "void_reason": payment.void_reason,
        "tenant": {"name": tenant.full_name, "phone": tenant.phone},
        "unit": {"label": unit.label, "property_name": prop.name,
                 "address": f"{prop.address_line}, {prop.city}, {prop.state} {prop.pincode}"},
        "owner": {"name": owner.full_name, "phone": owner.phone},
        "applied_to": [{"description": d, "amount": a} for a, d in rows],
        "advance_credit": ZERO if payment.is_void else payment.amount - applied,
        "outstanding_now": ledger.tenancy_balance(tenancy.id)["outstanding"],
    }


def _locked_tenancy(tenancy_id):
    t = owned(Tenancy).filter(Tenancy.id == tenancy_id).with_for_update().first()
    if t is None:
        raise NotFound("Tenancy")
    return t


# ---- rent dues ---------------------------------------------------------------
@bp.post("/rent/generate")
@roles_required("owner")
def generate():
    created = ledger.ensure_owner(g.user.id, utils.today_ist())
    db.session.commit()
    return jsonify({"created": created})


@bp.get("/rent/charges")
@roles_required("owner")
def list_charges():
    """Charges for a month (default: this month), or every overdue charge with ?overdue=true.
    Opening this page also creates any rent charges that have come due."""
    today = utils.today_ist()
    ledger.ensure_owner(g.user.id, today)
    db.session.commit()

    q = RentCharge.query.filter(RentCharge.owner_id == g.user.id)
    if request.args.get("include_void") != "true":
        q = q.filter(RentCharge.is_void.is_(False))
    if tid := request.args.get("tenancy_id", type=int):
        q = q.filter(RentCharge.tenancy_id == tid)
    overdue_only = request.args.get("overdue") == "true"
    if overdue_only:
        q = q.filter(RentCharge.due_date < today)
    else:
        month = _parse_month(request.args.get("month")) or ledger.month_start(today)
        q = q.filter(RentCharge.period_month == month)
    items = charge_dicts(q.order_by(RentCharge.due_date, RentCharge.id).limit(500).all(), today)
    if overdue_only:
        items = [i for i in items if i["is_overdue"]]
    if st := request.args.get("status"):
        items = [i for i in items if (i["is_overdue"] if st == "overdue" else i["status"] == st)]
    live = [i for i in items if not i["is_void"]]
    summary = {
        "charged": sum((i["amount"] for i in live), ZERO),
        "paid": sum((i["paid"] for i in live), ZERO),
        "outstanding": sum((i["outstanding"] for i in live), ZERO),
        "overdue": sum((i["outstanding"] for i in live if i["is_overdue"]), ZERO),
        "overdue_count": sum(1 for i in live if i["is_overdue"]),
    }
    return jsonify({"items": items, "summary": summary})


@bp.post("/charges")
@roles_required("owner")
def add_charge():
    data = ManualChargeSchema().load(request.get_json(silent=True) or {})
    tenancy = _locked_tenancy(data["tenancy_id"])
    charge = ledger.add_manual_charge(g.user.id, tenancy, data["charge_type"], data["amount"], data["due_date"],
                                      data["description"])
    audit("charge.create", "charge", charge.id, {"type": data["charge_type"], "amount": str(data["amount"])})
    db.session.commit()
    return jsonify({"charge": charge_dicts([charge], utils.today_ist())[0]}), 201


@bp.post("/charges/<int:charge_id>/void")
@roles_required("owner")
def void_charge(charge_id):
    charge = get_owned_or_404(RentCharge, charge_id, "Charge")
    data = VoidSchema().load(request.get_json(silent=True) or {})
    _locked_tenancy(charge.tenancy_id)
    ledger.void_charge(charge, data["reason"])
    audit("charge.void", "charge", charge.id, {"reason": data["reason"], "amount": str(charge.amount)})
    db.session.commit()
    return jsonify({"charge": charge_dicts([charge], utils.today_ist())[0]})


@bp.post("/charges/<int:charge_id>/late-fee")
@roles_required("owner")
def late_fee(charge_id):
    charge = get_owned_or_404(RentCharge, charge_id, "Charge")
    _locked_tenancy(charge.tenancy_id)
    fee = ledger.apply_late_fee(charge, utils.today_ist())
    audit("charge.late_fee", "charge", fee.id, {"for_charge": charge.id, "amount": str(fee.amount)})
    db.session.commit()
    return jsonify({"charge": charge_dicts([fee], utils.today_ist())[0]}), 201


# ---- payments -----------------------------------------------------------------
@bp.post("/payments")
@roles_required("owner")
def create_payment():
    data = PaymentSchema().load(request.get_json(silent=True) or {})
    today = utils.today_ist()
    tenancy = _locked_tenancy(data["tenancy_id"])
    ledger.ensure_charges(tenancy, today)  # make sure the month being paid exists
    payment = ledger.record_payment(g.user.id, g.user.id, tenancy, data["amount"], data["paid_on"], data["method"],
                                    data.get("reference"), data.get("charge_id"), today)
    audit("payment.create", "payment", payment.id,
          {"amount": str(payment.amount), "receipt": payment.receipt_number, "tenancy_id": tenancy.id})
    notify_tenant(db.session.get(Tenant, tenancy.tenant_id), "payment_received",
                  f"We received ₹{payment.amount:,.2f} on {payment.paid_on:%d %b %Y}. Receipt {payment.receipt_number}.",
                  "/my-home", None, "Payment received")
    db.session.commit()
    return jsonify({"payment": payment_dicts([payment])[0], "balance": ledger.tenancy_balance(tenancy.id)}), 201


@bp.get("/payments")
@roles_required("owner")
def list_payments():
    q = RentPayment.query.filter(RentPayment.owner_id == g.user.id)
    if request.args.get("include_void") != "true":
        q = q.filter(RentPayment.is_void.is_(False))
    if tid := request.args.get("tenancy_id", type=int):
        q = q.filter(RentPayment.tenancy_id == tid)
    if month := _parse_month(request.args.get("month")):
        q = q.filter(RentPayment.paid_on >= month, RentPayment.paid_on <= ledger.month_end(month))
    rows = q.order_by(RentPayment.paid_on.desc(), RentPayment.id.desc()).limit(500).all()
    items = payment_dicts(rows)
    return jsonify({"items": items, "total_amount": sum((i["amount"] for i in items if not i["is_void"]), ZERO)})


@bp.get("/payments/export")
@roles_required("owner")
def export_payments():
    q = RentPayment.query.filter(RentPayment.owner_id == g.user.id, RentPayment.is_void.is_(False))
    month = _parse_month(request.args.get("month"))
    if month:
        q = q.filter(RentPayment.paid_on >= month, RentPayment.paid_on <= ledger.month_end(month))
    items = payment_dicts(q.order_by(RentPayment.paid_on, RentPayment.id).all())

    def safe(v):  # stop spreadsheet apps from running a cell that starts with = + - @
        v = "" if v is None else str(v)
        return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Receipt", "Date", "Tenant", "Property", "Unit", "Amount", "Method", "Reference"])
    for i in items:
        w.writerow([i["receipt_number"], i["paid_on"].isoformat(), safe(i["tenant_name"]), safe(i["property_name"]),
                    safe(i["unit_label"]), i["amount"], i["method"], safe(i["reference"])])
    name = f"payments-{month.strftime('%Y-%m')}.csv" if month else "payments-all.csv"
    return Response(buf.getvalue(), mimetype="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@bp.get("/payments/<int:payment_id>/receipt")
@roles_required("owner")
def receipt(payment_id):
    return jsonify({"receipt": receipt_payload(get_owned_or_404(RentPayment, payment_id, "Payment"))})


@bp.post("/payments/<int:payment_id>/void")
@roles_required("owner")
def void_payment(payment_id):
    payment = get_owned_or_404(RentPayment, payment_id, "Payment")
    data = VoidSchema().load(request.get_json(silent=True) or {})
    _locked_tenancy(payment.tenancy_id)
    ledger.void_payment(payment, data["reason"])
    audit("payment.void", "payment", payment.id,
          {"reason": data["reason"], "amount": str(payment.amount), "receipt": payment.receipt_number})
    db.session.commit()
    return jsonify({"payment": payment_dicts([payment])[0], "balance": ledger.tenancy_balance(payment.tenancy_id)})


# ---- per-tenancy ledger -----------------------------------------------------------
@bp.get("/tenancies/<int:tenancy_id>/ledger")
@roles_required("owner")
def tenancy_ledger(tenancy_id):
    tenancy = get_owned_or_404(Tenancy, tenancy_id, "Tenancy")
    today = utils.today_ist()
    if ledger.ensure_charges(tenancy, today):
        db.session.commit()
    return jsonify(ledger_payload(tenancy, today))


@bp.patch("/tenancies/<int:tenancy_id>/rent-start")
@roles_required("owner")
def set_rent_start(tenancy_id):
    data = RentStartSchema().load(request.get_json(silent=True) or {})
    tenancy = _locked_tenancy(tenancy_id)
    old = tenancy.billing_start_date or tenancy.move_in_date
    ledger.set_rent_start(tenancy, data["rent_start_date"], utils.today_ist())
    audit("tenancy.rent_start", "tenancy", tenancy.id,
          {"from": old.isoformat(), "to": data["rent_start_date"].isoformat()})
    db.session.commit()
    return jsonify(ledger_payload(tenancy, utils.today_ist()))


# ---- scheduled job (Render cron / GitHub Actions) -----------------------------------
@bp.post("/jobs/generate-rent")
def job_generate_rent():
    """Creates due rent charges for every owner. Protected by the JOB_TOKEN environment variable."""
    expected = os.getenv("JOB_TOKEN", "")
    given = request.headers.get("X-Job-Token", "")
    if not expected or not hmac.compare_digest(expected, given):
        raise NotFound("Resource")
    today, total = utils.today_ist(), 0
    for (owner_id,) in db.session.query(Tenancy.owner_id).distinct().all():
        total += ledger.ensure_owner(owner_id, today)
        db.session.commit()
    return jsonify({"created": total})
