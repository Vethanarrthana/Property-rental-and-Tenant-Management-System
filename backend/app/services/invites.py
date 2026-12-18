import hashlib
import secrets
from datetime import timedelta

from ..models import Tenant, utcnow

INVITE_DAYS = 7


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_invite(tenant) -> str:
    """Creates a fresh single-use token. Only its hash is stored, so it cannot be recovered later."""
    token = secrets.token_urlsafe(32)
    tenant.invite_token_hash = _hash(token)
    tenant.invite_expires_at = utcnow() + timedelta(days=INVITE_DAYS)
    return token


def find_by_token(token: str):
    if not token:
        return None
    return (Tenant.query.filter(Tenant.invite_token_hash == _hash(token),
                                Tenant.invite_expires_at > utcnow(),
                                Tenant.is_archived.is_(False),
                                Tenant.user_id.is_(None)).first())


def consume(tenant):
    tenant.invite_token_hash = None
    tenant.invite_expires_at = None
