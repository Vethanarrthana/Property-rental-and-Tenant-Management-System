from flask import Blueprint, g, jsonify, request

from ..errors import NotFound
from ..extensions import db
from ..models import Notification
from ..security import roles_required

bp = Blueprint("notifications", __name__, url_prefix="/api/notifications")


def _shape(n):
    return {"id": n.id, "kind": n.kind, "message": n.message, "link": n.link,
            "is_read": n.is_read, "created_at": n.created_at}


@bp.get("")
@roles_required()
def list_mine():
    limit = min(max(request.args.get("limit", 30, type=int), 1), 100)
    rows = (Notification.query.filter_by(user_id=g.user.id)
            .order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit).all())
    unread = Notification.query.filter_by(user_id=g.user.id, is_read=False).count()
    return jsonify({"items": [_shape(n) for n in rows], "unread_count": unread})


@bp.post("/read-all")
@roles_required()
def read_all():
    Notification.query.filter_by(user_id=g.user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return "", 204


@bp.post("/<int:note_id>/read")
@roles_required()
def read_one(note_id):
    n = Notification.query.filter_by(id=note_id, user_id=g.user.id).first()
    if n is None:
        raise NotFound("Notification")
    n.is_read = True
    db.session.commit()
    return jsonify({"notification": _shape(n)})
