from decimal import Decimal

from flask import Blueprint, g, jsonify, request
from sqlalchemy import func

from .. import utils
from ..errors import NotFound
from ..extensions import db
from ..models import DepositTransaction, Property, RentalAgreement, Tenancy, Tenant, Unit
from ..schemas import (AgreementUpdateSchema, EndTenancySchema, MoveInSchema, RenewSchema)
from ..security import audit, get_owned_or_404, owned, roles_required
from ..serializers import agreement_dict, tenancy_dict
from ..services import ledger
from ..services import tenancy as svc
from ..utils import paginate

bp = Blueprint("tenancies", __name__, url_prefix="/api")


def _deposit_received(tenancy_id):
    total = (db.session.query(func.coalesce(func.sum(DepositTransaction.amount), 0))
             .filter(DepositTransaction.tenancy_id == tenancy_id, DepositTransaction.kind == "received",
                     DepositTransaction.status == "final", DepositTransaction.owner_id == g.user.id).scalar())
    return Decimal(total).quantize(Decimal("0.01"))


def _detail(tenancy):
    unit = db.session.get(Unit, tenancy.unit_id)
    prop = db.session.get(Property, unit.property_id)
    tenant = db.session.get(Tenant, tenancy.tenant_id)
    agreements = (RentalAgreement.query.filter_by(tenancy_id=tenancy.id)
                  .order_by(RentalAgreement.start_date.desc(), RentalAgreement.id.desc()).all())
    d = tenancy_dict(tenancy, unit=unit, property_name=prop.name, tenant=tenant, agreements=agreements,
                     deposit_received=_deposit_received(tenancy.id))
    d["balance"] = ledger.tenancy_balance(tenancy.id)
    return d


# ---- tenancies -----------------------------------------------------------
@bp.get("/tenancies")
@roles_required("owner")
def list_tenancies():
    q = (db.session.query(Tenancy, Unit, Property.name, Tenant)
         .join(Unit, Unit.id == Tenancy.unit_id).join(Property, Property.id == Unit.property_id)
         .join(Tenant, Tenant.id == Tenancy.tenant_id).filter(Tenancy.owner_id == g.user.id))
    if st := request.args.get("status"):
        q = q.filter(Tenancy.status == st)
    if uid := request.args.get("unit_id", type=int):
        q = q.filter(Tenancy.unit_id == uid)
    if tid := request.args.get("tenant_id", type=int):
        q = q.filter(Tenancy.tenant_id == tid)
    q = q.order_by(Tenancy.move_in_date.desc(), Tenancy.id.desc())
    page = paginate(q, lambda row: row)
    page["items"] = [tenancy_dict(t, unit=u, property_name=pn, tenant=tn) for t, u, pn, tn in page["items"]]
    return jsonify(page)


@bp.post("/tenancies")
@roles_required("owner")
def move_in():
    """Assigns a tenant to an available unit: creates the tenancy and its first agreement,
    optionally records the deposit received, and marks the unit occupied, all in one transaction."""
    data = MoveInSchema().load(request.get_json(silent=True) or {})
    unit = (owned(Unit).filter(Unit.id == data["unit_id"]).with_for_update().first())  # lock against double booking
    if unit is None:
        raise NotFound("Unit")
    tenant = get_owned_or_404(Tenant, data["tenant_id"], "Tenant")
    tenancy, agreement = svc.start_tenancy(
        g.user.id, g.user.id, unit, tenant, data["move_in_date"], data["agreement"], data["deposit_received"],
        data.get("rent_start_date"))
    ledger.ensure_charges(tenancy, utils.today_ist())
    audit("tenancy.move_in", "tenancy", tenancy.id, {"unit_id": unit.id, "tenant_id": tenant.id})
    db.session.commit()
    return jsonify({"tenancy": _detail(tenancy)}), 201


@bp.get("/tenancies/<int:tenancy_id>")
@roles_required("owner")
def get_tenancy(tenancy_id):
    return jsonify({"tenancy": _detail(get_owned_or_404(Tenancy, tenancy_id, "Tenancy"))})


@bp.post("/tenancies/<int:tenancy_id>/end")
@roles_required("owner")
def end_tenancy(tenancy_id):
    tenancy = get_owned_or_404(Tenancy, tenancy_id, "Tenancy")
    data = EndTenancySchema().load(request.get_json(silent=True) or {})
    unit = owned(Unit).filter(Unit.id == tenancy.unit_id).with_for_update().one()
    svc.end_tenancy(tenancy, unit, data["move_out_date"])
    ledger.on_move_out(tenancy, utils.today_ist())
    audit("tenancy.move_out", "tenancy", tenancy.id, {"move_out_date": data["move_out_date"].isoformat()})
    db.session.commit()
    return jsonify({"tenancy": _detail(tenancy)})


@bp.get("/units/<int:unit_id>/history")
@roles_required("owner")
def unit_history(unit_id):
    unit = get_owned_or_404(Unit, unit_id, "Unit")
    rows = (db.session.query(Tenancy, Tenant).join(Tenant, Tenant.id == Tenancy.tenant_id)
            .filter(Tenancy.unit_id == unit.id, Tenancy.owner_id == g.user.id)
            .order_by(Tenancy.move_in_date.desc()).all())
    return jsonify({"items": [tenancy_dict(t, tenant=tn) for t, tn in rows]})


# ---- agreements ----------------------------------------------------------
@bp.get("/agreements")
@roles_required("owner")
def list_agreements():
    today = utils.today_ist()
    q = (db.session.query(RentalAgreement, Tenancy, Unit, Property.name, Tenant)
         .join(Tenancy, Tenancy.id == RentalAgreement.tenancy_id)
         .join(Unit, Unit.id == Tenancy.unit_id).join(Property, Property.id == Unit.property_id)
         .join(Tenant, Tenant.id == Tenancy.tenant_id).filter(RentalAgreement.owner_id == g.user.id))
    status = request.args.get("status")
    if status == "active":
        q = q.filter(RentalAgreement.status == "active", RentalAgreement.end_date >= today)
    elif status == "expired":
        q = q.filter(RentalAgreement.status == "active", RentalAgreement.end_date < today)
    elif status in ("renewed", "terminated"):
        q = q.filter(RentalAgreement.status == status)
    if (within := request.args.get("expiring_within", type=int)) is not None:
        from datetime import timedelta
        q = q.filter(RentalAgreement.status == "active", RentalAgreement.end_date <= today + timedelta(days=within))
    q = q.order_by(RentalAgreement.end_date, RentalAgreement.id)
    page = paginate(q, lambda row: row)
    items = []
    for a, t, u, pname, tn in page["items"]:
        d = agreement_dict(a)
        d.update(tenant_name=tn.full_name, unit_label=u.label, property_name=pname,
                 tenancy_status=t.status, unit_id=u.id, tenant_id=tn.id)
        items.append(d)
    page["items"] = items
    return jsonify(page)


@bp.patch("/agreements/<int:agreement_id>")
@roles_required("owner")
def update_agreement(agreement_id):
    ag = get_owned_or_404(RentalAgreement, agreement_id, "Agreement")
    data = AgreementUpdateSchema().load(request.get_json(silent=True) or {})
    if ag.status != "active":
        from ..errors import Conflict
        raise Conflict("Only the current agreement can be edited. Use renewal to change rent or dates.")
    for k, v in data.items():
        setattr(ag, k, v)
    audit("agreement.update", "agreement", ag.id, {"fields": list(data)})
    db.session.commit()
    return jsonify({"agreement": agreement_dict(ag)})


@bp.post("/agreements/<int:agreement_id>/renew")
@roles_required("owner")
def renew(agreement_id):
    old = get_owned_or_404(RentalAgreement, agreement_id, "Agreement")
    data = RenewSchema().load(request.get_json(silent=True) or {})
    tenancy = owned(Tenancy).filter(Tenancy.id == old.tenancy_id).with_for_update().one()
    new = svc.renew_agreement(old, tenancy, data)
    audit("agreement.renew", "agreement", new.id, {"renewed_from": old.id})
    db.session.commit()
    return jsonify({"agreement": agreement_dict(new)}), 201
