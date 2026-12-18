"""Shape model objects into API responses. Never include password hashes or tokens."""


def user_dict(u):
    return {
        "id": u.id, "email": u.email, "full_name": u.full_name, "phone": u.phone,
        "role": u.role, "is_active": u.is_active,
        "created_at": u.created_at, "last_login_at": u.last_login_at,
    }


def unit_dict(u, property_name=None):
    d = {
        "id": u.id, "property_id": u.property_id, "label": u.label,
        "bedrooms": u.bedrooms, "bathrooms": u.bathrooms, "area_sqft": u.area_sqft,
        "monthly_rent": u.monthly_rent, "security_deposit": u.security_deposit,
        "facilities": u.facilities or [], "status": u.status, "is_archived": u.is_archived,
        "created_at": u.created_at,
    }
    if property_name is not None:
        d["property_name"] = property_name
    return d


def property_dict(p, counts=None, units=None):
    d = {
        "id": p.id, "name": p.name, "address_line": p.address_line, "city": p.city,
        "state": p.state, "pincode": p.pincode, "property_type": p.property_type,
        "description": p.description, "is_archived": p.is_archived, "created_at": p.created_at,
    }
    if counts is not None:
        d["unit_count"], d["occupied_count"] = counts
    if units is not None:
        d["units"] = [unit_dict(u) for u in units]
    return d


# ---- Phase 2 ---------------------------------------------------------------
def _today():
    from . import utils
    return utils.today_ist()


def tenant_dict(t, current=None):
    from .models import utcnow
    pending = bool(t.invite_token_hash and t.invite_expires_at and t.invite_expires_at > utcnow())
    d = {
        "id": t.id, "full_name": t.full_name, "phone": t.phone, "email": t.email,
        "emergency_contact_name": t.emergency_contact_name,
        "emergency_contact_phone": t.emergency_contact_phone,
        "has_account": t.user_id is not None, "invite_pending": pending,
        "is_archived": t.is_archived, "created_at": t.created_at,
    }
    if current is not None:
        d["current_tenancy"] = current or None
    return d


def agreement_dict(a):
    today = _today()
    active = a.status == "active"
    return {
        "id": a.id, "tenancy_id": a.tenancy_id, "start_date": a.start_date, "end_date": a.end_date,
        "monthly_rent": a.monthly_rent, "security_deposit": a.security_deposit,
        "rent_due_day": a.rent_due_day, "notice_period_days": a.notice_period_days,
        "escalation_percent": a.escalation_percent, "late_fee_per_day": a.late_fee_per_day,
        "grace_days": a.grace_days, "notes": a.notes, "renewed_from_id": a.renewed_from_id,
        "status": a.status,
        # 'active' in the database but past its end date is shown as expired
        "effective_status": "expired" if active and a.end_date < today else a.status,
        "days_to_expiry": (a.end_date - today).days if active else None,
    }


def tenancy_dict(t, unit=None, property_name=None, tenant=None, agreements=None, deposit_received=None):
    d = {
        "id": t.id, "unit_id": t.unit_id, "tenant_id": t.tenant_id, "status": t.status,
        "move_in_date": t.move_in_date, "move_out_date": t.move_out_date,
        "rent_start_date": t.billing_start_date or t.move_in_date,
    }
    if unit is not None:
        d["unit"] = {"id": unit.id, "label": unit.label, "property_id": unit.property_id,
                     "property_name": property_name}
    if tenant is not None:
        d["tenant"] = {"id": tenant.id, "full_name": tenant.full_name, "phone": tenant.phone}
    if agreements is not None:
        d["agreements"] = [agreement_dict(a) for a in agreements]
    if deposit_received is not None:
        d["deposit_received"] = deposit_received
    return d


# ---- Phase 4 ---------------------------------------------------------------
def vendor_dict(v):
    return {"id": v.id, "name": v.name, "phone": v.phone, "trade": v.trade, "is_archived": v.is_archived}


def update_dict(u, names):
    return {"id": u.id, "status_from": u.status_from, "status_to": u.status_to, "note": u.note,
            "created_at": u.created_at, "author": names.get(u.author_id, "")}


def request_dict(r, unit=None, property_name=None, tenant_name=None, vendor=None, updates=None):
    d = {
        "id": r.id, "unit_id": r.unit_id, "tenant_id": r.tenant_id, "category": r.category, "title": r.title,
        "description": r.description, "priority": r.priority, "status": r.status, "vendor_id": r.vendor_id,
        "cost": r.cost, "resolved_at": r.resolved_at, "closed_at": r.closed_at, "created_at": r.created_at,
    }
    if unit is not None:
        d["unit_label"] = unit
    if property_name is not None:
        d["property_name"] = property_name
    if tenant_name is not None:
        d["tenant_name"] = tenant_name
    if vendor is not None:
        d["vendor"] = {"id": vendor.id, "name": vendor.name, "phone": vendor.phone, "trade": vendor.trade}
    if updates is not None:
        d["updates"] = updates
    return d


def deposit_tx_dict(t, names=None):
    return {"id": t.id, "kind": t.kind, "status": t.status, "amount": t.amount, "reason": t.reason,
            "created_at": t.created_at, "created_by": (names or {}).get(t.created_by, "")}
