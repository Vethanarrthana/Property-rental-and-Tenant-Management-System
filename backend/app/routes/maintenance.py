from flask import Blueprint, g, jsonify, request
from sqlalchemy import or_

from ..errors import NotFound
from ..extensions import db
from ..models import MaintenanceRequest, MaintenanceUpdate, Property, Tenant, Unit, User, Vendor
from ..schemas import (AssignSchema, MaintenanceCreateSchema, MaintenanceStatusSchema, MaintenanceUpdateSchema,
                       VendorSchema, VendorUpdateSchema)
from ..security import audit, get_owned_or_404, owned, roles_required
from ..serializers import request_dict, update_dict, vendor_dict
from ..services import maintenance as svc
from ..services.notify import notify_tenant
from ..utils import like_escape, paginate

bp = Blueprint("maintenance", __name__, url_prefix="/api")


def _tell_tenant(req, message):
    if req.tenant_id:
        notify_tenant(db.session.get(Tenant, req.tenant_id), "repair_update", message, "/my-repairs/" + str(req.id), None,
                      "Repair update")


def _names(user_ids):
    if not user_ids:
        return {}
    return {u.id: u.full_name for u in User.query.filter(User.id.in_(user_ids)).all()}


def _listing(rows):
    """rows: (MaintenanceRequest, unit label, property name, tenant name) -> serialised items."""
    return [request_dict(r, unit=ul, property_name=pn, tenant_name=tn) for r, ul, pn, tn in rows]


def _base_query():
    return (db.session.query(MaintenanceRequest, Unit.label, Property.name, Tenant.full_name)
            .join(Unit, Unit.id == MaintenanceRequest.unit_id)
            .join(Property, Property.id == Unit.property_id)
            .outerjoin(Tenant, Tenant.id == MaintenanceRequest.tenant_id))


def _detail(req):
    unit = db.session.get(Unit, req.unit_id)
    prop = db.session.get(Property, unit.property_id)
    tenant = db.session.get(Tenant, req.tenant_id) if req.tenant_id else None
    vendor = db.session.get(Vendor, req.vendor_id) if req.vendor_id else None
    ups = MaintenanceUpdate.query.filter_by(request_id=req.id).order_by(MaintenanceUpdate.created_at).all()
    names = _names({u.author_id for u in ups})
    return request_dict(req, unit=unit.label, property_name=prop.name, tenant_name=tenant.full_name if tenant else None,
                        vendor=vendor, updates=[update_dict(u, names) for u in ups])


# ---- vendors -----------------------------------------------------------------
@bp.get("/vendors")
@roles_required("owner")
def list_vendors():
    q = owned(Vendor).filter(Vendor.is_archived.is_(request.args.get("archived") == "true"))
    if s := request.args.get("search"):
        like = f"%{like_escape(s)}%"
        q = q.filter(or_(Vendor.name.ilike(like, escape="\\"), Vendor.trade.ilike(like, escape="\\")))
    q = q.order_by(Vendor.name, Vendor.id)
    return jsonify(paginate(q, vendor_dict))


@bp.post("/vendors")
@roles_required("owner")
def create_vendor():
    data = VendorSchema().load(request.get_json(silent=True) or {})
    v = Vendor(owner_id=g.user.id, **data)
    db.session.add(v)
    db.session.flush()
    audit("vendor.create", "vendor", v.id)
    db.session.commit()
    return jsonify({"vendor": vendor_dict(v)}), 201


@bp.patch("/vendors/<int:vendor_id>")
@roles_required("owner")
def update_vendor(vendor_id):
    v = get_owned_or_404(Vendor, vendor_id, "Vendor")
    data = VendorUpdateSchema().load(request.get_json(silent=True) or {})
    for k, val in data.items():
        setattr(v, k, val)
    audit("vendor.update", "vendor", v.id, {"fields": list(data)})
    db.session.commit()
    return jsonify({"vendor": vendor_dict(v)})


@bp.post("/vendors/<int:vendor_id>/archive")
@roles_required("owner")
def archive_vendor(vendor_id):
    v = get_owned_or_404(Vendor, vendor_id, "Vendor")
    v.is_archived = True  # past repairs keep their vendor; the vendor just cannot be chosen for new work
    audit("vendor.archive", "vendor", v.id)
    db.session.commit()
    return jsonify({"vendor": vendor_dict(v)})


@bp.post("/vendors/<int:vendor_id>/restore")
@roles_required("owner")
def restore_vendor(vendor_id):
    v = get_owned_or_404(Vendor, vendor_id, "Vendor")
    v.is_archived = False
    audit("vendor.restore", "vendor", v.id)
    db.session.commit()
    return jsonify({"vendor": vendor_dict(v)})


# ---- requests (owner) ---------------------------------------------------------
@bp.get("/maintenance")
@roles_required("owner")
def list_requests():
    q = _base_query().filter(MaintenanceRequest.owner_id == g.user.id)
    if st := request.args.get("status"):
        if st == "open":
            q = q.filter(MaintenanceRequest.status.in_(("open", "assigned", "in_progress", "reopened")))
        else:
            q = q.filter(MaintenanceRequest.status == st)
    if pid := request.args.get("property_id", type=int):
        q = q.filter(Property.id == pid)
    if uid := request.args.get("unit_id", type=int):
        q = q.filter(MaintenanceRequest.unit_id == uid)
    if pr := request.args.get("priority"):
        q = q.filter(MaintenanceRequest.priority == pr)
    q = q.order_by(MaintenanceRequest.created_at.desc(), MaintenanceRequest.id.desc())
    page = paginate(q, lambda row: row)
    page["items"] = _listing(page["items"])
    return jsonify(page)


@bp.post("/maintenance")
@roles_required("owner")
def create_request():
    data = MaintenanceCreateSchema().load(request.get_json(silent=True) or {})
    unit = owned(Unit).filter(Unit.id == data["unit_id"]).first()
    if unit is None:
        raise NotFound("Unit")
    if data.get("tenant_id"):
        get_owned_or_404(Tenant, data["tenant_id"], "Tenant")
    req = MaintenanceRequest(owner_id=g.user.id, unit_id=unit.id, tenant_id=data.get("tenant_id"),
                             raised_by=g.user.id, category=data["category"], title=data["title"],
                             description=data["description"], priority=data["priority"], status="open")
    db.session.add(req)
    db.session.flush()
    db.session.add(MaintenanceUpdate(request_id=req.id, author_id=g.user.id, status_from=None, status_to="open",
                                     note="Request logged"))
    audit("maintenance.create", "maintenance", req.id, {"unit_id": unit.id})
    db.session.commit()
    return jsonify({"request": _detail(req)}), 201


@bp.get("/maintenance/<int:request_id>")
@roles_required("owner")
def get_request(request_id):
    return jsonify({"request": _detail(get_owned_or_404(MaintenanceRequest, request_id, "Request"))})


@bp.post("/maintenance/<int:request_id>/assign")
@roles_required("owner")
def assign_vendor(request_id):
    req = get_owned_or_404(MaintenanceRequest, request_id, "Request")
    data = AssignSchema().load(request.get_json(silent=True) or {})
    svc.assign(req, g.user.id, data["vendor_id"], data.get("note"))
    audit("maintenance.assign", "maintenance", req.id, {"vendor_id": data["vendor_id"]})
    _tell_tenant(req, f"Your repair '{req.title}' has been assigned to a contractor.")
    db.session.commit()
    return jsonify({"request": _detail(req)})


@bp.post("/maintenance/<int:request_id>/status")
@roles_required("owner")
def set_status(request_id):
    req = get_owned_or_404(MaintenanceRequest, request_id, "Request")
    data = MaintenanceStatusSchema().load(request.get_json(silent=True) or {})
    svc.move(req, g.user.id, data["status"], data.get("note"))
    audit("maintenance.status", "maintenance", req.id, {"to": data["status"]})
    _tell_tenant(req, f"Update on '{req.title}': {data['status'].replace('_', ' ')}.")
    db.session.commit()
    return jsonify({"request": _detail(req)})


@bp.post("/maintenance/<int:request_id>/close")
@roles_required("owner")
def close_request(request_id):
    req = get_owned_or_404(MaintenanceRequest, request_id, "Request")
    svc.move(req, g.user.id, "closed", "Closed by owner")
    audit("maintenance.close", "maintenance", req.id)
    db.session.commit()
    return jsonify({"request": _detail(req)})


@bp.patch("/maintenance/<int:request_id>")
@roles_required("owner")
def update_request(request_id):
    req = get_owned_or_404(MaintenanceRequest, request_id, "Request")
    data = MaintenanceUpdateSchema().load(request.get_json(silent=True) or {})
    if "priority" in data:
        req.priority = data["priority"]
    if "cost" in data:
        svc.set_cost(req, data["cost"])
    if note := data.get("note"):
        db.session.add(MaintenanceUpdate(request_id=req.id, author_id=g.user.id, status_from=req.status,
                                         status_to=req.status, note=note))
    audit("maintenance.update", "maintenance", req.id, {"fields": list(data)})
    db.session.commit()
    return jsonify({"request": _detail(req)})
