from datetime import datetime, timezone

from flask import Blueprint, current_app, g, jsonify, request
from flask_jwt_extended import (create_access_token, create_refresh_token,
                                get_jwt_identity, jwt_required)
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from ..errors import ApiError
from ..extensions import db, limiter
from ..models import User
from ..schemas import (ChangePasswordSchema, ForgotPasswordSchema, LoginSchema,
                       ProfileSchema, RegisterSchema, ResetPasswordSchema)
from ..security import audit, check_password, hash_password, roles_required
from ..serializers import user_dict
from ..services.mailer import send_email

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def issue_tokens(user):
    claims = {"role": user.role, "tv": user.token_version}
    ident = str(user.id)
    return {
        "access_token": create_access_token(ident, additional_claims=claims),
        "refresh_token": create_refresh_token(ident, additional_claims=claims),
    }


def _reset_serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="password-reset")


@bp.post("/register")
@limiter.limit("10 per hour")
def register():
    """Public sign-up creates OWNER accounts only. Tenants join through an owner's invite;
    admins are created from the command line."""
    data = RegisterSchema().load(request.get_json(silent=True) or {})
    if User.query.filter_by(email=data["email"]).first():
        raise ApiError(409, "email_taken", "An account with this email already exists.",
                       {"email": ["An account with this email already exists."]})
    user = User(email=data["email"], password_hash=hash_password(data["password"]),
                full_name=data["full_name"], phone=data["phone"], role="owner")
    db.session.add(user)
    db.session.flush()
    g.user = user
    audit("user.register", "user", user.id)
    db.session.commit()
    return jsonify({"user": user_dict(user), **issue_tokens(user)}), 201


@bp.post("/login")
@limiter.limit("10 per minute")
def login():
    data = LoginSchema().load(request.get_json(silent=True) or {})
    user = User.query.filter_by(email=data["email"].lower()).first()
    ok = check_password(data["password"], user.password_hash if user else None)
    if not ok:
        raise ApiError(401, "invalid_credentials", "Incorrect email or password.")
    if not user.is_active:
        raise ApiError(403, "account_disabled", "This account has been deactivated. Contact support.")
    user.last_login_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify({"user": user_dict(user), **issue_tokens(user)})


@bp.post("/refresh")
@jwt_required(refresh=True)
def refresh():
    user = db.session.get(User, int(get_jwt_identity()))
    return jsonify({"access_token": create_access_token(
        str(user.id), additional_claims={"role": user.role, "tv": user.token_version})})


@bp.post("/logout")
@roles_required()
def logout():
    """The client discards its tokens. Pass {"all_devices": true} to revoke every session."""
    body = request.get_json(silent=True) or {}
    if body.get("all_devices"):
        g.user.token_version += 1
        db.session.commit()
    return "", 204


@bp.get("/me")
@roles_required()
def me():
    return jsonify({"user": user_dict(g.user)})


@bp.patch("/me")
@roles_required()
def update_me():
    data = ProfileSchema().load(request.get_json(silent=True) or {})
    for k, v in data.items():
        setattr(g.user, k, v)
    audit("user.update_profile", "user", g.user.id, {"fields": list(data)})
    db.session.commit()
    return jsonify({"user": user_dict(g.user)})


@bp.post("/change-password")
@limiter.limit("10 per hour")
@roles_required()
def change_password():
    data = ChangePasswordSchema().load(request.get_json(silent=True) or {})
    if not check_password(data["current_password"], g.user.password_hash):
        raise ApiError(422, "validation_error", "Current password is incorrect.",
                       {"current_password": ["Current password is incorrect."]})
    g.user.password_hash = hash_password(data["new_password"])
    g.user.token_version += 1  # signs out every other device
    audit("user.change_password", "user", g.user.id)
    db.session.commit()
    return jsonify(issue_tokens(g.user))


@bp.post("/forgot-password")
@limiter.limit("5 per hour")
def forgot_password():
    data = ForgotPasswordSchema().load(request.get_json(silent=True) or {})
    user = User.query.filter_by(email=data["email"].lower()).first()
    if user and user.is_active:
        token = _reset_serializer().dumps({"uid": user.id, "h": user.password_hash[-12:]})
        base = current_app.config.get("FRONTEND_URL", "http://localhost:5173")
        send_email(user.email, "Reset your password",
                   f"Hello {user.full_name},\n\nUse this link to set a new password "
                   f"(valid for 1 hour):\n{base}/reset-password?token={token}\n\n"
                   "If you did not request this, you can ignore this email.")
    # Same response whether or not the account exists (prevents account enumeration)
    return jsonify({"message": "If that email is registered, a reset link has been sent."})


@bp.post("/reset-password")
@limiter.limit("10 per hour")
def reset_password():
    data = ResetPasswordSchema().load(request.get_json(silent=True) or {})
    try:
        payload = _reset_serializer().loads(data["token"], max_age=3600)
    except SignatureExpired:
        raise ApiError(400, "token_expired", "This reset link has expired. Request a new one.")
    except BadSignature:
        raise ApiError(400, "token_invalid", "This reset link is not valid.")
    user = db.session.get(User, payload.get("uid"))
    # the hash fragment makes the link single-use: it stops matching once the password changes
    if not user or not user.is_active or user.password_hash[-12:] != payload.get("h"):
        raise ApiError(400, "token_invalid", "This reset link is not valid.")
    user.password_hash = hash_password(data["password"])
    user.token_version += 1
    g.user = user
    audit("user.reset_password", "user", user.id)
    db.session.commit()
    return jsonify({"message": "Password updated. You can sign in now."})
