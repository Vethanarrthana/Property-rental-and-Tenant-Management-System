from flask import Blueprint, g, jsonify, request

from ..errors import ApiError, NotFound
from ..extensions import db
from ..models import User
from ..security import audit, roles_required
from ..serializers import user_dict

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@bp.get("/users")
@roles_required("admin")
def list_users():
    q = User.query.order_by(User.created_at.desc())
    role = request.args.get("role")
    if role in ("owner", "tenant", "admin"):
        q = q.filter(User.role == role)
    return jsonify({"items": [user_dict(u) for u in q.limit(200).all()]})


@bp.patch("/users/<int:user_id>")
@roles_required("admin")
def set_active(user_id):
    body = request.get_json(silent=True) or {}
    if not isinstance(body.get("is_active"), bool):
        raise ApiError(422, "validation_error", "is_active must be true or false.")
    user = db.session.get(User, user_id)
    if not user:
        raise NotFound("User")
    if user.id == g.user.id:
        raise ApiError(409, "conflict", "You cannot deactivate your own account.")
    user.is_active = body["is_active"]
    user.token_version += 1  # drops existing sessions immediately
    audit("user.activate" if user.is_active else "user.deactivate", "user", user.id)
    db.session.commit()
    return jsonify({"user": user_dict(user)})


@bp.get("/audit")
@roles_required("admin")
def audit_all():
    """Every recorded change in the system. Admins only; the detail column holds no passwords or tokens."""
    from ..models import AuditLog
    from ..utils import paginate
    q = AuditLog.query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    if action := request.args.get("action"):
        q = q.filter(AuditLog.action.like(action.replace("%", "") + "%"))
    if actor := request.args.get("actor_id", type=int):
        q = q.filter(AuditLog.actor_id == actor)
    return jsonify(paginate(q, lambda a: {"id": a.id, "actor_id": a.actor_id, "action": a.action, "entity": a.entity,
                                          "entity_id": a.entity_id, "detail": a.detail, "ip": a.ip,
                                          "created_at": a.created_at}))
