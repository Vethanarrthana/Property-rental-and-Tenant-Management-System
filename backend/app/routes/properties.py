from flask import Blueprint, g, jsonify, request
from sqlalchemy import case, func, or_

from ..errors import ApiError, Conflict
from ..extensions import db
from ..models import Property, Tenancy, Tenant, Unit
from ..schemas import PropertySchema, PropertyUpdateSchema, UnitSchema, UnitUpdateSchema
from ..security import audit, get_owned_or_404, owned, roles_required
from ..serializers import property_dict, unit_dict
from ..utils import like_escape, paginate

bp = Blueprint("properties", __name__, url_prefix="/api")


def _counts_for(property_ids):
    if not property_ids:
        return {}
    rows = (
        db.session.query(
            Unit.property_id,
            func.count(Unit.id),
            func.count(case((Unit.status == "occupied", 1))),
        )
        .filter(Unit.property_id.in_(property_ids), Unit.is_archived.is_(False))
        .group_by(Unit.property_id)
        .all()
    )
    return {pid: (total, occ) for pid, total, occ in rows}


def _check_unique_labels(labels):
    seen = set()
    for label in labels:
        key = label.lower()
        if key in seen:
            raise ApiError(422, "validation_error", "Unit labels must be unique within a property.",
                           {"units": [f'Duplicate unit label "{label}".']})
        seen.add(key)


def _new_unit(prop, data):
    status = data.get("status", "available")
    if status == "occupied":
        raise ApiError(422, "validation_error", "Occupied is set automatically when a tenant is assigned.",
                       {"status": ["Occupied is set automatically when a tenant is assigned."]})
    return Unit(
        owner_id=g.user.id, property_id=prop.id, label=data["label"],
        bedrooms=data["bedrooms"], bathrooms=data["bathrooms"], area_sqft=data.get("area_sqft"),
        monthly_rent=data["monthly_rent"], security_deposit=data["security_deposit"],
        facilities=sorted(set(data["facilities"])), status=status,
    )


# ---- properties ----------------------------------------------------------
@bp.get("/properties")
@roles_required("owner")
def list_properties():
    q = owned(Property).filter(Property.is_archived.is_(request.args.get("archived") == "true"))
    if t := request.args.get("type"):
        q = q.filter(Property.property_type == t)
    if city := request.args.get("city"):
        q = q.filter(Property.city.ilike(like_escape(city), escape="\\"))
    if s := request.args.get("search"):
        like = f"%{like_escape(s)}%"
        q = q.filter(or_(Property.name.ilike(like, escape="\\"),
                         Property.address_line.ilike(like, escape="\\"),
                         Property.city.ilike(like, escape="\\")))
    q = q.order_by(Property.created_at.desc(), Property.id.desc())
    page = paginate(q, lambda p: p)
    counts = _counts_for([p.id for p in page["items"]])
    page["items"] = [property_dict(p, counts.get(p.id, (0, 0))) for p in page["items"]]
    return jsonify(page)


@bp.post("/properties")
@roles_required("owner")
def create_property():
    data = PropertySchema().load(request.get_json(silent=True) or {})
    units = data.pop("units", [])
    _check_unique_labels([u["label"] for u in units])
    prop = Property(owner_id=g.user.id, **data)
    db.session.add(prop)
    db.session.flush()
    for u in units:
        db.session.add(_new_unit(prop, u))
    db.session.flush()
    audit("property.create", "property", prop.id, {"units": len(units)})
    db.session.commit()
    return jsonify({"property": property_dict(prop, units=prop.units.filter_by(is_archived=False).all())}), 201


@bp.get("/properties/<int:property_id>")
@roles_required("owner")
def get_property(property_id):
    prop = get_owned_or_404(Property, property_id, "Property")
    units = prop.units.filter_by(is_archived=False).order_by(Unit.label).all()
    counts = (len(units), sum(1 for u in units if u.status == "occupied"))
    d = property_dict(prop, counts, units)
    # who lives in each occupied unit (for the unit table)
    occupied = {u.id for u in units if u.status == "occupied"}
    if occupied:
        rows = (db.session.query(Tenancy.unit_id, Tenancy.id, Tenant.full_name)
                .join(Tenant, Tenant.id == Tenancy.tenant_id)
                .filter(Tenancy.unit_id.in_(occupied), Tenancy.status == "active").all())
        by_unit = {uid: {"tenancy_id": tid, "tenant_name": name} for uid, tid, name in rows}
        for ud in d["units"]:
            ud["current_tenancy"] = by_unit.get(ud["id"])
    return jsonify({"property": d})


@bp.patch("/properties/<int:property_id>")
@roles_required("owner")
def update_property(property_id):
    prop = get_owned_or_404(Property, property_id, "Property")
    data = PropertyUpdateSchema().load(request.get_json(silent=True) or {})
    for k, v in data.items():
        setattr(prop, k, v)
    audit("property.update", "property", prop.id, {"fields": list(data)})
    db.session.commit()
    return jsonify({"property": property_dict(prop)})


@bp.post("/properties/<int:property_id>/archive")
@roles_required("owner")
def archive_property(property_id):
    prop = get_owned_or_404(Property, property_id, "Property")
    if prop.units.filter(Unit.status == "occupied", Unit.is_archived.is_(False)).count():
        raise Conflict("This property has occupied units. End those tenancies before archiving.")
    prop.is_archived = True
    prop.units.update({Unit.is_archived: True})
    audit("property.archive", "property", prop.id)
    db.session.commit()
    return jsonify({"property": property_dict(prop)})


@bp.post("/properties/<int:property_id>/restore")
@roles_required("owner")
def restore_property(property_id):
    prop = get_owned_or_404(Property, property_id, "Property")
    prop.is_archived = False
    prop.units.update({Unit.is_archived: False})
    audit("property.restore", "property", prop.id)
    db.session.commit()
    return jsonify({"property": property_dict(prop)})


# ---- units ---------------------------------------------------------------
@bp.get("/units")
@roles_required("owner")
def list_units():
    q = (db.session.query(Unit, Property.name)
         .join(Property, Property.id == Unit.property_id)
         .filter(Unit.owner_id == g.user.id, Unit.is_archived.is_(False), Property.is_archived.is_(False)))
    if pid := request.args.get("property_id", type=int):
        q = q.filter(Unit.property_id == pid)
    if st := request.args.get("status"):
        q = q.filter(Unit.status == st)
    q = q.order_by(Property.name, Unit.label)
    total = q.count()
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = min(max(request.args.get("per_page", 50, type=int), 1), 100)
    rows = q.offset((page - 1) * per_page).limit(per_page).all()
    return jsonify({"items": [unit_dict(u, pname) for u, pname in rows],
                    "total": total, "page": page, "per_page": per_page})


@bp.post("/properties/<int:property_id>/units")
@roles_required("owner")
def add_unit(property_id):
    prop = get_owned_or_404(Property, property_id, "Property")
    if prop.is_archived:
        raise Conflict("This property is archived. Restore it before adding units.")
    data = UnitSchema().load(request.get_json(silent=True) or {})
    if prop.units.filter(func.lower(Unit.label) == data["label"].lower()).first():
        raise ApiError(422, "validation_error", "A unit with this label already exists.",
                       {"label": ["A unit with this label already exists."]})
    unit = _new_unit(prop, data)
    db.session.add(unit)
    db.session.flush()
    audit("unit.create", "unit", unit.id, {"property_id": prop.id})
    db.session.commit()
    return jsonify({"unit": unit_dict(unit)}), 201


@bp.get("/units/<int:unit_id>")
@roles_required("owner")
def get_unit(unit_id):
    unit = get_owned_or_404(Unit, unit_id, "Unit")
    return jsonify({"unit": unit_dict(unit, unit.property.name)})


@bp.patch("/units/<int:unit_id>")
@roles_required("owner")
def update_unit(unit_id):
    unit = get_owned_or_404(Unit, unit_id, "Unit")
    data = UnitUpdateSchema().load(request.get_json(silent=True) or {})
    if (new_status := data.get("status")) is not None and new_status != unit.status:
        if new_status == "occupied":
            raise ApiError(422, "validation_error", "Occupied is set automatically when a tenant is assigned.",
                           {"status": ["Occupied is set automatically when a tenant is assigned."]})
        if unit.status == "occupied":
            raise Conflict("This unit is occupied. End the tenancy to change its status.")
    elif "status" in data:
        data.pop("status")
    if "label" in data and data["label"].lower() != unit.label.lower():
        clash = Unit.query.filter(Unit.property_id == unit.property_id, func.lower(Unit.label) == data["label"].lower()).first()
        if clash:
            raise ApiError(422, "validation_error", "A unit with this label already exists.",
                           {"label": ["A unit with this label already exists."]})
    if "facilities" in data:
        data["facilities"] = sorted(set(data["facilities"]))
    for k, v in data.items():
        setattr(unit, k, v)
    audit("unit.update", "unit", unit.id, {"fields": list(data)})
    db.session.commit()
    return jsonify({"unit": unit_dict(unit)})


@bp.post("/units/<int:unit_id>/archive")
@roles_required("owner")
def archive_unit(unit_id):
    unit = get_owned_or_404(Unit, unit_id, "Unit")
    if unit.status == "occupied":
        raise Conflict("This unit is occupied. End the tenancy before archiving it.")
    unit.is_archived = True
    audit("unit.archive", "unit", unit.id)
    db.session.commit()
    return jsonify({"unit": unit_dict(unit)})
