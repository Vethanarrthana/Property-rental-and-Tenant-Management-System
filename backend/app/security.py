"""Password hashing, auth decorators and the owner-scoping helpers.

Every owner-owned query goes through `owned()` / `get_owned_or_404()` so a record
belonging to another owner can never be read or changed by guessing an ID.
Records of other owners return 404 (not 403) so IDs cannot be enumerated.
"""
import re
from functools import wraps

import bcrypt
from flask import g, request
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

from .errors import ApiError, NotFound
from .extensions import db
from .models import AuditLog, User

_DUMMY_HASH = bcrypt.hashpw(b"dummy-password-for-timing", bcrypt.gensalt()).decode()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode()


def check_password(password: str, password_hash: str | None) -> bool:
    # Always run a hash comparison, even for unknown users, to keep timing uniform.
    target = (password_hash or _DUMMY_HASH).encode()
    ok = bcrypt.checkpw(password.encode("utf-8"), target)
    return ok and password_hash is not None


def validate_password_strength(password: str):
    """Returns an error message or None."""
    if len(password) < 8:
        return "Use at least 8 characters."
    if len(password.encode("utf-8")) > 72:
        return "Use at most 72 characters."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Include at least one letter and one number."
    return None


def current_user() -> User:
    return g.user


def roles_required(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            verify_jwt_in_request()
            user = getattr(g, "_verified_user", None)  # loaded once by the token check; skip a second query
            if user is None or user.id != int(get_jwt_identity()):
                user = db.session.get(User, int(get_jwt_identity()))
            if user is None or not user.is_active:
                raise ApiError(401, "unauthorized", "Please sign in again.")
            if roles and user.role not in roles:
                raise ApiError(403, "forbidden", "You do not have permission to do that.")
            g.user = user
            return fn(*args, **kwargs)
        return wrapper
    return decorator


# ---- owner scoping -------------------------------------------------------
def owned(model):
    """Query restricted to the signed-in owner's rows."""
    return model.query.filter(model.owner_id == g.user.id)


def get_owned_or_404(model, obj_id, what="Record"):
    obj = owned(model).filter(model.id == obj_id).first()
    if obj is None:
        raise NotFound(what)
    return obj


# ---- audit ---------------------------------------------------------------
def audit(action, entity, entity_id=None, detail=None):
    """Add an audit row to the current transaction (committed with the caller's change)."""
    actor = getattr(g, "user", None)
    db.session.add(AuditLog(
        actor_id=actor.id if actor else None,
        action=action, entity=entity, entity_id=entity_id, detail=detail,
        ip=request.headers.get("X-Forwarded-For", request.remote_addr),
    ))
