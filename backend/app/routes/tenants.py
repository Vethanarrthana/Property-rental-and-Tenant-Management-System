from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy import exists, or_

from ..errors import ApiError, Conflict
from ..extensions import db
from ..models import Property, Tenancy, Tenant, Unit
from ..schemas import TenantSchema, TenantUpdateSchema
from ..security import audit, get_owned_or_404, owned, roles_required
from ..serializers import tenancy_dict, tenant_dict
from ..services import invites
from ..services.mailer import send_email
from ..utils import like_escape, paginate

bp = Blueprint("tenants", __name__, url_prefix="/api/tenants")


def _current_map(tenant_ids):
    """tenant_id -> summary of their active tenancy (first one if several)."""
    if not tenant_ids:
        return {}
    rows = (db.session.query(Tenancy, Unit.label, Property.name)
            .join(Unit, Unit.id == Tenancy.unit_id).join(Property, Property.id == Unit.property_id)
            .filter(Tenancy.tenant_id.in_(tenant_ids), Tenancy.status == "active")
            .order_by(Tenancy.move_in_date).all())
    out = {}
    for t, label, pname in rows:
        out.setdefault(t.tenant_id, {"tenancy_id": t.id, "unit_label": label, "property_name": pname,
                                     "move_in_date": t.move_in_date})
    return out


def _check_duplicate_phone(phone, exclude_id=None):
    q = owned(Tenant).filter(Tenant.phone == phone, Tenant.is_archived.is_(False))
    if exclude_id:
        q = q.filter(Tenant.id != exclude_id)
    if q.first():
        msg = "You already have a tenant with this phone number."
        raise ApiError(422, "validation_error", msg, {"phone": [msg]})


@bp.get("")
@roles_required("owner")
def list_tenants():
    q = owned(Tenant).filter(Tenant.is_archived.is_(request.args.get("archived") == "true"))
    active = exists().where(Tenancy.tenant_id == Tenant.id, Tenancy.status == "active")
    status = request.args.get("status")
    if status == "current":
        q = q.filter(active)
    elif status == "previous":
        q = q.filter(~active)
    if s := request.args.get("search"):
        like = f"%{like_escape(s)}%"
        q = q.filter(or_(Tenant.full_name.ilike(like, escape="\\"), Tenant.phone.ilike(like, escape="\\"),
                         Tenant.email.ilike(like, escape="\\")))
    q = q.order_by(Tenant.full_name, Tenant.id)
    page = paginate(q, lambda t: t)
    current = _current_map([t.id for t in page["items"]])
    page["items"] = [tenant_dict(t, current.get(t.id, {})) for t in page["items"]]
    return jsonify(page)


@bp.post("")
@roles_required("owner")
def create_tenant():
    data = TenantSchema().load(request.get_json(silent=True) or {})
    _check_duplicate_phone(data["phone"])
    tenant = Tenant(owner_id=g.user.id, **data)
    db.session.add(tenant)
    db.session.flush()
    audit("tenant.create", "tenant", tenant.id)
    db.session.commit()
    return jsonify({"tenant": tenant_dict(tenant, {})}), 201


@bp.get("/<int:tenant_id>")
@roles_required("owner")
def get_tenant(tenant_id):
    tenant = get_owned_or_404(Tenant, tenant_id, "Tenant")
    rows = (db.session.query(Tenancy, Unit, Property.name)
            .join(Unit, Unit.id == Tenancy.unit_id).join(Property, Property.id == Unit.property_id)
            .filter(Tenancy.tenant_id == tenant.id, Tenancy.owner_id == g.user.id)
            .order_by(Tenancy.move_in_date.desc()).all())
    history = [tenancy_dict(t, unit=u, property_name=pname) for t, u, pname in rows]
    current = next((h for h in history if h["status"] == "active"), None)
    d = tenant_dict(tenant, {} if not current else {
        "tenancy_id": current["id"], "unit_label": current["unit"]["label"],
        "property_name": current["unit"]["property_name"], "move_in_date": current["move_in_date"]})
    d["tenancies"] = history
    return jsonify({"tenant": d})


@bp.patch("/<int:tenant_id>")
@roles_required("owner")
def update_tenant(tenant_id):
    tenant = get_owned_or_404(Tenant, tenant_id, "Tenant")
    data = TenantUpdateSchema().load(request.get_json(silent=True) or {})
    if "phone" in data and data["phone"] != tenant.phone:
        _check_duplicate_phone(data["phone"], exclude_id=tenant.id)
    for k, v in data.items():
        setattr(tenant, k, v)
    audit("tenant.update", "tenant", tenant.id, {"fields": list(data)})
    db.session.commit()
    return jsonify({"tenant": tenant_dict(tenant)})


@bp.post("/<int:tenant_id>/archive")
@roles_required("owner")
def archive_tenant(tenant_id):
    tenant = get_owned_or_404(Tenant, tenant_id, "Tenant")
    if Tenancy.query.filter_by(tenant_id=tenant.id, status="active").first():
        raise Conflict("This tenant currently rents a unit. End the tenancy before archiving.")
    tenant.is_archived = True
    invites.consume(tenant)
    audit("tenant.archive", "tenant", tenant.id)
    db.session.commit()
    return jsonify({"tenant": tenant_dict(tenant)})


@bp.post("/<int:tenant_id>/restore")
@roles_required("owner")
def restore_tenant(tenant_id):
    tenant = get_owned_or_404(Tenant, tenant_id, "Tenant")
    tenant.is_archived = False
    audit("tenant.restore", "tenant", tenant.id)
    db.session.commit()
    return jsonify({"tenant": tenant_dict(tenant)})


@bp.post("/<int:tenant_id>/invite")
@roles_required("owner")
def invite_tenant(tenant_id):
    """Creates a sign-up link for the tenant. The link is shown once: share it by WhatsApp or email."""
    tenant = get_owned_or_404(Tenant, tenant_id, "Tenant")
    if tenant.is_archived:
        raise Conflict("Restore this tenant before inviting them.")
    if tenant.user_id:
        raise Conflict("This tenant already has an account.")
    token = invites.issue_invite(tenant)
    url = f"{current_app.config['FRONTEND_URL']}/join?token={token}"
    emailed = False
    if tenant.email:
        emailed = send_email(tenant.email, "You're invited to view your tenancy",
                             f"Hello {tenant.full_name},\n\n{g.user.full_name} has invited you to see your rent, "
                             f"agreement and maintenance requests online.\n\nCreate your account: {url}\n\n"
                             "This link works once and expires in 7 days.")
    audit("tenant.invite", "tenant", tenant.id, {"emailed": emailed})
    db.session.commit()
    return jsonify({"invite_url": url, "expires_at": tenant.invite_expires_at, "emailed": emailed})
