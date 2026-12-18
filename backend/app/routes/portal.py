"""Read-only tenant portal: a tenant sees only tenancies linked to their own account."""
from flask import Blueprint, g, jsonify, request

from .. import utils

from ..extensions import db
from ..errors import ApiError, NotFound
from ..models import (DepositTransaction, MaintenanceRequest, MaintenanceUpdate, Property, RentalAgreement,
                      RentPayment, Tenancy, Tenant, Unit, User)
from ..schemas import DisputeSchema, NoteSchema, TenantRequestSchema
from ..services import deposit as dep
from ..services import ledger
from ..services import maintenance as msvc
from ..services.notify import notify
from ..security import audit
from ..security import roles_required
from ..serializers import agreement_dict, tenancy_dict

bp = Blueprint("portal", __name__, url_prefix="/api/portal")


@bp.get("/tenancies")
@roles_required("tenant")
def my_tenancies():
    rows = (db.session.query(Tenancy, Unit, Property, Tenant, User)
            .join(Tenant, Tenant.id == Tenancy.tenant_id)
            .join(Unit, Unit.id == Tenancy.unit_id).join(Property, Property.id == Unit.property_id)
            .join(User, User.id == Tenancy.owner_id)
            .filter(Tenant.user_id == g.user.id)
            .order_by(Tenancy.status, Tenancy.move_in_date.desc()).all())
    items = []
    for t, unit, prop, tenant, owner in rows:
        d = tenancy_dict(t, unit=unit, property_name=prop.name)
        d["unit"]["address"] = f"{prop.address_line}, {prop.city} {prop.pincode}"
        d["owner"] = {"name": owner.full_name, "phone": owner.phone}
        current = (RentalAgreement.query.filter_by(tenancy_id=t.id, status="active").first()
                   or RentalAgreement.query.filter_by(tenancy_id=t.id).order_by(RentalAgreement.end_date.desc()).first())
        d["agreement"] = agreement_dict(current) if current else None
        items.append(d)
    return jsonify({"items": items})


def _own_tenancy(tenancy_id):
    t = (Tenancy.query.join(Tenant, Tenant.id == Tenancy.tenant_id)
         .filter(Tenancy.id == tenancy_id, Tenant.user_id == g.user.id).first())
    if t is None:
        raise NotFound("Tenancy")
    return t


@bp.get("/tenancies/<int:tenancy_id>/ledger")
@roles_required("tenant")
def my_ledger(tenancy_id):
    from .rent import ledger_payload
    tenancy = _own_tenancy(tenancy_id)
    today = utils.today_ist()
    if tenancy.status == "active" and ledger.ensure_charges(tenancy, today):
        db.session.commit()
    return jsonify(ledger_payload(tenancy, today))


@bp.get("/payments/<int:payment_id>/receipt")
@roles_required("tenant")
def my_receipt(payment_id):
    from .rent import receipt_payload
    payment = db.session.get(RentPayment, payment_id)
    if payment is None:
        raise NotFound("Payment")
    _own_tenancy(payment.tenancy_id)  # 404 unless this tenancy belongs to the signed-in tenant
    return jsonify({"receipt": receipt_payload(payment)})



# ---- maintenance (tenant) ----------------------------------------------------------
from .maintenance import _base_query, _detail, _listing  # noqa: E402


def _my_active_tenancies():
    return (Tenancy.query.join(Tenant, Tenant.id == Tenancy.tenant_id)
            .filter(Tenant.user_id == g.user.id, Tenancy.status == "active").all())


def _my_request(request_id):
    """A request the signed-in tenant raised or that was logged for their tenant record. Otherwise 404."""
    req = db.session.get(MaintenanceRequest, request_id)
    if req is None or req.tenant_id is None:
        raise NotFound("Request")
    if db.session.get(Tenant, req.tenant_id).user_id != g.user.id:
        raise NotFound("Request")
    return req


@bp.get("/maintenance")
@roles_required("tenant")
def my_requests():
    tenant_ids = [t.id for t in Tenant.query.filter_by(user_id=g.user.id).all()]
    q = (_base_query().filter(MaintenanceRequest.tenant_id.in_(tenant_ids))
         .order_by(MaintenanceRequest.created_at.desc(), MaintenanceRequest.id.desc()))
    return jsonify({"items": _listing(q.all())})


@bp.post("/maintenance")
@roles_required("tenant")
def report_problem():
    data = TenantRequestSchema().load(request.get_json(silent=True) or {})
    actives = _my_active_tenancies()
    if not actives:
        raise ApiError(409, "conflict", "You do not have an active tenancy, so there is no home to report a problem for.")
    if data.get("unit_id"):
        match = [t for t in actives if t.unit_id == data["unit_id"]]
        if not match:
            raise NotFound("Unit")
        tenancy = match[0]
    elif len(actives) == 1:
        tenancy = actives[0]
    else:
        msg = "Choose which home this is about."
        raise ApiError(422, "validation_error", msg, {"unit_id": [msg]})
    req = MaintenanceRequest(owner_id=tenancy.owner_id, unit_id=tenancy.unit_id, tenant_id=tenancy.tenant_id,
                             raised_by=g.user.id, category=data["category"], title=data["title"],
                             description=data["description"], priority=data["priority"], status="open")
    db.session.add(req)
    db.session.flush()
    db.session.add(MaintenanceUpdate(request_id=req.id, author_id=g.user.id, status_from=None, status_to="open",
                                     note="Reported by tenant"))
    audit("maintenance.report", "maintenance", req.id, {"by": "tenant"})
    notify(tenancy.owner_id, "repair_reported", f"New repair reported: {req.title}", "/maintenance/" + str(req.id),
           None, "New repair reported")
    db.session.commit()
    return jsonify({"request": _detail(req)}), 201


@bp.get("/maintenance/<int:request_id>")
@roles_required("tenant")
def my_request(request_id):
    return jsonify({"request": _detail(_my_request(request_id))})


@bp.post("/maintenance/<int:request_id>/confirm")
@roles_required("tenant")
def confirm_fixed(request_id):
    req = _my_request(request_id)
    msvc.tenant_confirm(req, g.user.id)
    audit("maintenance.confirm", "maintenance", req.id, {"by": "tenant"})
    notify(req.owner_id, "repair_update", f"Tenant confirmed the repair is fixed: {req.title}",
           f"/maintenance/{req.id}", None)
    db.session.commit()
    return jsonify({"request": _detail(req)})


@bp.post("/maintenance/<int:request_id>/reopen")
@roles_required("tenant")
def reopen(request_id):
    req = _my_request(request_id)
    data = NoteSchema().load(request.get_json(silent=True) or {})
    msvc.tenant_reopen(req, g.user.id, data["note"])
    audit("maintenance.reopen", "maintenance", req.id, {"by": "tenant"})
    notify(req.owner_id, "repair_update", f"Tenant says the repair is still not fixed: {req.title}",
           f"/maintenance/{req.id}", None)
    db.session.commit()
    return jsonify({"request": _detail(req)})


# ---- deposit (tenant) ----------------------------------------------------------------
@bp.get("/tenancies/<int:tenancy_id>/deposit")
@roles_required("tenant")
def my_deposit(tenancy_id):
    from .deposit import tx_list
    tenancy = _own_tenancy(tenancy_id)
    return jsonify({"summary": dep.summary(tenancy), "transactions": tx_list(tenancy.id, tenant_view=True)})


@bp.post("/deposit-transactions/<int:tx_id>/dispute")
@roles_required("tenant")
def dispute_deduction(tx_id):
    tx = db.session.get(DepositTransaction, tx_id)
    if tx is None:
        raise NotFound("Deduction")
    _own_tenancy(tx.tenancy_id)
    data = DisputeSchema().load(request.get_json(silent=True) or {})
    dep.dispute(tx, data["reason"])
    audit("deposit.dispute", "deposit", tx.id, {"by": "tenant"})
    notify(tx.owner_id, "deposit_disputed", f"Tenant disputed a deduction of ₹{tx.amount:,.2f}", "/tenancies/" + str(tx.tenancy_id), None,
           "Deposit deduction disputed")
    db.session.commit()
    return jsonify({"message": "Your dispute has been sent to your owner."})
