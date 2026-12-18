from flask import Blueprint, g, jsonify, request

from ..extensions import db
from ..models import DepositTransaction, Tenancy, User
from ..schemas import DepositAmountSchema, DepositResolveSchema, RefundSchema
from ..security import audit, get_owned_or_404, roles_required
from ..serializers import deposit_tx_dict
from ..services import deposit as dep
from ..services.notify import notify_tenant
from ..models import Tenant

bp = Blueprint("deposit", __name__, url_prefix="/api")


def tx_list(tenancy_id, tenant_view=False):
    rows = (DepositTransaction.query.filter_by(tenancy_id=tenancy_id)
            .order_by(DepositTransaction.created_at, DepositTransaction.id).all())
    names = {u.id: u.full_name for u in User.query.filter(User.id.in_({r.created_by for r in rows})).all()} if rows else {}
    out = []
    for r in rows:
        d = deposit_tx_dict(r, names)
        if tenant_view:
            d.pop("created_by", None)  # the owner's name is not needed in the tenant view
        out.append(d)
    return out


def _tell_tenant_deduction(tenancy, tx):
    notify_tenant(db.session.get(Tenant, tenancy.tenant_id), "deduction_proposed",
                  f"A deduction of ₹{tx.amount:,.2f} from your deposit is proposed: {tx.reason}. "
                  "You can dispute it from My home.", "/my-home", None, "Deposit deduction proposed")


@bp.get("/tenancies/<int:tenancy_id>/deposit")
@roles_required("owner")
def deposit_detail(tenancy_id):
    tenancy = get_owned_or_404(Tenancy, tenancy_id, "Tenancy")
    return jsonify({"summary": dep.summary(tenancy), "transactions": tx_list(tenancy.id)})


@bp.post("/tenancies/<int:tenancy_id>/deposit/received")
@roles_required("owner")
def top_up(tenancy_id):
    tenancy = get_owned_or_404(Tenancy, tenancy_id, "Tenancy")
    data = DepositAmountSchema().load(request.get_json(silent=True) or {})
    tx = dep.add_received(tenancy, g.user.id, data["amount"], data["reason"])
    audit("deposit.received", "deposit", tx.id, {"amount": str(tx.amount)})
    db.session.commit()
    return jsonify({"summary": dep.summary(tenancy), "transactions": tx_list(tenancy.id)}), 201


@bp.post("/tenancies/<int:tenancy_id>/deposit/deductions")
@roles_required("owner")
def propose_deduction(tenancy_id):
    tenancy = get_owned_or_404(Tenancy, tenancy_id, "Tenancy")
    data = DepositAmountSchema().load(request.get_json(silent=True) or {})
    tx = dep.propose_deduction(tenancy, g.user.id, data["amount"], data["reason"])
    audit("deposit.propose", "deposit", tx.id, {"amount": str(tx.amount)})
    _tell_tenant_deduction(tenancy, tx)
    db.session.commit()
    return jsonify({"summary": dep.summary(tenancy), "transactions": tx_list(tenancy.id)}), 201


@bp.post("/tenancies/<int:tenancy_id>/deposit/outstanding-rent")
@roles_required("owner")
def propose_outstanding(tenancy_id):
    """Proposes deducting unpaid rent and charges from the deposit, using the exact amount owed."""
    tenancy = get_owned_or_404(Tenancy, tenancy_id, "Tenancy")
    tx = dep.propose_outstanding_rent(tenancy, g.user.id)
    audit("deposit.propose", "deposit", tx.id, {"amount": str(tx.amount), "reason": "outstanding rent"})
    _tell_tenant_deduction(tenancy, tx)
    db.session.commit()
    return jsonify({"summary": dep.summary(tenancy), "transactions": tx_list(tenancy.id)}), 201


@bp.post("/deposit-transactions/<int:tx_id>/resolve")
@roles_required("owner")
def resolve(tx_id):
    tx = get_owned_or_404(DepositTransaction, tx_id, "Deduction")
    data = DepositResolveSchema().load(request.get_json(silent=True) or {})
    dep.resolve(tx, g.user.id, data["decision"], data.get("note"))
    audit("deposit.resolve", "deposit", tx.id, {"decision": data["decision"]})
    db.session.commit()
    tenancy = get_owned_or_404(Tenancy, tx.tenancy_id, "Tenancy")
    return jsonify({"summary": dep.summary(tenancy), "transactions": tx_list(tenancy.id)})


@bp.post("/tenancies/<int:tenancy_id>/deposit/refund")
@roles_required("owner")
def refund(tenancy_id):
    tenancy = get_owned_or_404(Tenancy, tenancy_id, "Tenancy")
    data = RefundSchema().load(request.get_json(silent=True) or {})
    tx = dep.refund(tenancy, g.user.id, data["amount"], data["reason"])
    audit("deposit.refund", "deposit", tx.id, {"amount": str(tx.amount)})
    notify_tenant(db.session.get(Tenant, tenancy.tenant_id), "refund_paid",
                  f"Your deposit refund of ₹{tx.amount:,.2f} has been recorded.", "/my-home", None, "Deposit refund")
    db.session.commit()
    return jsonify({"summary": dep.summary(tenancy), "transactions": tx_list(tenancy.id)}), 201
