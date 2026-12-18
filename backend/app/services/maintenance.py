"""Maintenance workflow.

Open -> Assigned -> In progress -> Resolved -> Closed
Reopened: a resolved or closed problem that came back. It then follows the same path again.

Owners move a request along. A tenant can confirm a resolved repair (closes it) or report that it
is still a problem (reopens it). Every change is written to maintenance_updates, so the history is never lost.
"""
from datetime import timedelta

from ..errors import ApiError, Conflict
from ..extensions import db
from ..models import Expense, MaintenanceUpdate, Unit, Vendor, utcnow

OWNER_MOVES = {
    "open": {"assigned"},
    "reopened": {"assigned", "in_progress", "resolved"},
    "assigned": {"in_progress", "resolved"},
    "in_progress": {"assigned", "resolved"},
    "resolved": {"closed", "reopened"},
    "closed": {"reopened"},
}
TENANT_CONFIRM_FROM = {"resolved"}
TENANT_REOPEN_FROM = {"resolved"}
REOPEN_WINDOW = timedelta(days=14)


def _log(req, actor_id, frm, to, note):
    db.session.add(MaintenanceUpdate(request_id=req.id, author_id=actor_id, status_from=frm, status_to=to, note=note))


def _vendor_or_fail(owner_id, vendor_id):
    v = Vendor.query.filter_by(id=vendor_id, owner_id=owner_id).first()
    if v is None:
        raise ApiError(422, "validation_error", "Choose one of your vendors.", {"vendor_id": ["Choose one of your vendors."]})
    if v.is_archived:
        raise ApiError(422, "validation_error", "That vendor is archived. Choose another vendor.",
                       {"vendor_id": ["That vendor is archived."]})
    return v


def assign(req, actor_id, vendor_id, note=None):
    if req.status in ("closed",):
        raise Conflict("This request is closed. Reopen it first.")
    vendor = _vendor_or_fail(req.owner_id, vendor_id)
    frm = req.status
    req.vendor_id = vendor.id
    if req.status in ("open", "reopened"):
        req.status = "assigned"
    _log(req, actor_id, frm, req.status, note or f"Assigned to {vendor.name} ({vendor.trade})")
    db.session.flush()


def move(req, actor_id, to, note=None):
    if to == req.status:
        raise Conflict(f"This request is already {to.replace('_', ' ')}.")
    if to == "in_progress" and req.vendor_id is None:
        raise Conflict("Assign a vendor before starting the work.")
    if to == "reopened" and not (note or "").strip():
        raise Conflict("Say what is still wrong when reopening a request.")
    if to not in OWNER_MOVES.get(req.status, set()):
        raise Conflict(f"A request that is {req.status.replace('_', ' ')} cannot move to {to.replace('_', ' ')}.")
    frm = req.status
    req.status = to
    if to == "resolved":
        req.resolved_at = utcnow()
    if to == "closed":
        req.closed_at = utcnow()
    _log(req, actor_id, frm, to, note)
    db.session.flush()


def tenant_confirm(req, actor_id):
    if req.status not in TENANT_CONFIRM_FROM:
        raise Conflict("Only a resolved request can be confirmed.")
    frm = req.status
    req.status = "closed"
    req.closed_at = utcnow()
    _log(req, actor_id, frm, "closed", "Confirmed fixed by tenant")
    db.session.flush()


def tenant_reopen(req, actor_id, note):
    if req.status not in TENANT_REOPEN_FROM:
        raise Conflict("Only a resolved request can be reopened.")
    if req.resolved_at and utcnow() - req.resolved_at > REOPEN_WINDOW:
        raise Conflict("This request was resolved more than 14 days ago. Please raise a new request.")
    frm = req.status
    req.status = "reopened"
    _log(req, actor_id, frm, "reopened", note)
    db.session.flush()


def set_cost(req, cost):
    if cost is None or cost <= 0:
        raise ApiError(422, "validation_error", "Enter a cost above zero.", {"cost": ["Enter a cost above zero."]})
    req.cost = cost
    sync_expense(req)


def sync_expense(req):
    """One maintenance expense per request, kept in line with the recorded cost. Expenses are never deleted."""
    if not req.cost or req.cost <= 0:
        return
    exp = Expense.query.filter_by(maintenance_request_id=req.id).first()
    if exp is None:
        unit = db.session.get(Unit, req.unit_id)
        db.session.add(Expense(owner_id=req.owner_id, property_id=unit.property_id, unit_id=req.unit_id,
                               maintenance_request_id=req.id, category="maintenance", amount=req.cost,
                               spent_on=(req.resolved_at or utcnow()).date(), note=f"Repair: {req.title}"))
    else:
        exp.amount = req.cost
    db.session.flush()
