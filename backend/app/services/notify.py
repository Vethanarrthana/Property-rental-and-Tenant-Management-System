"""Notifications: in-app messages plus optional email.

- In-app rows live in the notifications table. A dedupe_key stops the same reminder being created twice,
  so the daily job can run more than once a day without repeating itself.
- Email goes out only for kinds in EMAIL_KINDS and only when the recipient has an address. Email is
  best-effort: a failed send never breaks the action that triggered it.
"""
from ..extensions import db
from ..models import Notification, User
from .mailer import send_email

EMAIL_KINDS = {
    "rent_due", "overdue", "agreement_expiring", "repair_reported", "repair_update",
    "payment_received", "deduction_proposed", "refund_paid", "deposit_disputed",
}


def notify(user_id, kind, message, link=None, dedupe_key=None, subject=None):
    """Returns True when a new notification was created."""
    if user_id is None:
        return False
    if dedupe_key and Notification.query.filter_by(user_id=user_id, dedupe_key=dedupe_key).first():
        return False
    db.session.add(Notification(user_id=user_id, kind=kind, message=message[:255], link=link, dedupe_key=dedupe_key))
    db.session.flush()
    user = db.session.get(User, user_id)
    if user and user.email and kind in EMAIL_KINDS:
        send_email(user.email, subject or "Rental Manager update", f"{message}\n\n{link or ''}".strip())
    return True


def notify_tenant(tenant, kind, message, link=None, dedupe_key=None, subject=None):
    """In-app for tenants with an account. Tenants without one get the email directly, if they have an address."""
    if tenant.user_id:
        return notify(tenant.user_id, kind, message, link, dedupe_key, subject)
    if tenant.email and kind in EMAIL_KINDS:
        send_email(tenant.email, subject or "Rental Manager update", f"{message}\n\n{link or ''}".strip())
    return False
