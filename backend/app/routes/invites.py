"""Tenant invite links: preview, create an account from one, or attach one to an existing tenant account."""
from datetime import datetime, timezone

from flask import Blueprint, g, jsonify, request

from ..errors import ApiError
from ..extensions import db, limiter
from ..models import Tenant, User
from ..schemas import InviteAcceptSchema, InviteClaimSchema
from ..security import audit, hash_password, roles_required
from ..serializers import user_dict
from ..services import invites
from .auth import issue_tokens

bp = Blueprint("invites", __name__, url_prefix="/api/invites")

INVALID = ApiError(404, "invite_invalid", "This invite link is invalid or has expired. Ask your owner for a new one.")


@bp.get("/<token>")
@limiter.limit("30 per minute")
def preview(token):
    tenant = invites.find_by_token(token)
    if not tenant:
        raise INVALID
    owner = db.session.get(User, tenant.owner_id)
    return jsonify({"tenant_name": tenant.full_name, "owner_name": owner.full_name})


@bp.post("/accept")
@limiter.limit("10 per hour")
def accept():
    data = InviteAcceptSchema().load(request.get_json(silent=True) or {})
    tenant = invites.find_by_token(data["token"])
    if not tenant:
        raise INVALID
    if User.query.filter_by(email=data["email"]).first():
        msg = "An account with this email already exists. Sign in, then open the invite link again."
        raise ApiError(409, "email_taken", msg, {"email": [msg]})
    user = User(email=data["email"], password_hash=hash_password(data["password"]),
                full_name=tenant.full_name, phone=tenant.phone, role="tenant",
                last_login_at=datetime.now(timezone.utc))
    db.session.add(user)
    db.session.flush()
    tenant.user_id = user.id
    invites.consume(tenant)
    g.user = user
    audit("invite.accept", "tenant", tenant.id)
    db.session.commit()
    return jsonify({"user": user_dict(user), **issue_tokens(user)}), 201


@bp.post("/claim")
@limiter.limit("10 per hour")
@roles_required("tenant")
def claim():
    """A tenant who already has an account (from another owner) attaches this owner's tenant record to it."""
    data = InviteClaimSchema().load(request.get_json(silent=True) or {})
    tenant = invites.find_by_token(data["token"])
    if not tenant:
        raise INVALID
    if Tenant.query.filter_by(owner_id=tenant.owner_id, user_id=g.user.id).first():
        raise ApiError(409, "conflict", "Your account is already linked to this owner.")
    tenant.user_id = g.user.id
    invites.consume(tenant)
    audit("invite.claim", "tenant", tenant.id)
    db.session.commit()
    return jsonify({"message": "Linked. Your tenancy now appears in your account."})
