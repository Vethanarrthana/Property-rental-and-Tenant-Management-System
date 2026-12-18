"""Numbers for the dashboard and reports. Everything is computed from the ledger, so it always agrees with
the rent, payment and expense screens. Money is summed in Decimal and returned as strings.

Performance note: the database may be far from the server (a free Neon database can be an ocean away), so every
query costs a round trip. These functions fetch data with a fixed handful of grouped or joined queries and never
query inside a loop."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func

from ..extensions import db
from ..models import (Expense, MaintenanceRequest, Property, RentalAgreement, RentCharge, RentPayment, Tenancy,
                      Tenant, Unit)
from . import ledger

ZERO = Decimal("0.00")
OPEN_REPAIRS = ("open", "assigned", "in_progress", "reopened")


def _m(x):
    return f"{Decimal(x or 0):.2f}"


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


# ---- grouped building blocks (one query each) ------------------------------------
def collected_by_property(owner_id, start, end):
    """Money received in [start, end] per property. Deposit adjustments are not new cash, so they are left out."""
    rows = (db.session.query(Unit.property_id, func.coalesce(func.sum(RentPayment.amount), 0))
            .select_from(RentPayment)
            .join(Tenancy, Tenancy.id == RentPayment.tenancy_id).join(Unit, Unit.id == Tenancy.unit_id)
            .filter(RentPayment.owner_id == owner_id, RentPayment.is_void.is_(False), RentPayment.method != "deposit",
                    RentPayment.paid_on >= start, RentPayment.paid_on <= end)
            .group_by(Unit.property_id).all())
    return {pid: Decimal(total) for pid, total in rows}


def expenses_by_property(owner_id, start, end):
    rows = (db.session.query(Expense.property_id, func.coalesce(func.sum(Expense.amount), 0))
            .filter(Expense.owner_id == owner_id, Expense.spent_on >= start, Expense.spent_on <= end)
            .group_by(Expense.property_id).all())
    return {pid: Decimal(total) for pid, total in rows}


def monthly_series(owner_id, first_month, last_month):
    """{month_start: (charged, outstanding, collected)} for every month in the range, in three queries."""
    end = ledger.month_end(last_month)
    charges = (RentCharge.query.filter(RentCharge.owner_id == owner_id, RentCharge.is_void.is_(False),
                                       RentCharge.period_month >= first_month, RentCharge.period_month <= last_month).all())
    paid = ledger.paid_by_charge([c.id for c in charges])
    charged, outstanding, collected = defaultdict(lambda: ZERO), defaultdict(lambda: ZERO), defaultdict(lambda: ZERO)
    for c in charges:
        charged[c.period_month] += c.amount
        outstanding[c.period_month] += max(c.amount - paid.get(c.id, ZERO), ZERO)
    for paid_on, amount in (db.session.query(RentPayment.paid_on, RentPayment.amount)
                            .filter(RentPayment.owner_id == owner_id, RentPayment.is_void.is_(False),
                                    RentPayment.method != "deposit", RentPayment.paid_on >= first_month,
                                    RentPayment.paid_on <= end).all()):
        collected[paid_on.replace(day=1)] += amount
    out, m = {}, first_month
    while m <= last_month:
        out[m] = (charged[m], outstanding[m], collected[m])
        m = add_months(m, 1)
    return out


def overdue_items(owner_id, today):
    """Every unpaid charge past its due date, with who owes it. One joined query plus one for payments."""
    rows = (db.session.query(RentCharge, Tenancy.id, Tenant.full_name, Tenant.phone, Unit.label, Property.name, Property.id)
            .join(Tenancy, Tenancy.id == RentCharge.tenancy_id).join(Tenant, Tenant.id == Tenancy.tenant_id)
            .join(Unit, Unit.id == Tenancy.unit_id).join(Property, Property.id == Unit.property_id)
            .filter(RentCharge.owner_id == owner_id, RentCharge.is_void.is_(False), RentCharge.due_date < today)
            .order_by(RentCharge.due_date).all())
    paid = ledger.paid_by_charge([r[0].id for r in rows])
    out = []
    for c, tenancy_id, tenant_name, phone, unit_label, property_name, property_id in rows:
        owed = c.amount - paid.get(c.id, ZERO)
        if owed <= 0:
            continue
        out.append({"charge_id": c.id, "tenancy_id": tenancy_id, "tenant_name": tenant_name, "phone": phone,
                    "unit_label": unit_label, "property_name": property_name, "description": c.description,
                    "due_date": c.due_date, "days_overdue": (today - c.due_date).days, "owed": _m(owed),
                    "_owed": owed, "property_id": property_id})
    return out


# ---- dashboard -------------------------------------------------------------------------
def dashboard(owner_id, today):
    month = ledger.month_start(today)
    month_end = ledger.month_end(month)

    properties = Property.query.filter_by(owner_id=owner_id, is_archived=False).order_by(Property.name).all()

    # unit counts per property and status: one query
    status_rows = (db.session.query(Unit.property_id, Unit.status, func.count(Unit.id))
                   .join(Property, Property.id == Unit.property_id)
                   .filter(Unit.owner_id == owner_id, Unit.is_archived.is_(False), Property.is_archived.is_(False))
                   .group_by(Unit.property_id, Unit.status).all())
    per_prop_units = defaultdict(lambda: {"available": 0, "occupied": 0, "maintenance": 0})
    for pid, status, n in status_rows:
        per_prop_units[pid][status] = n
    total = sum(sum(v.values()) for v in per_prop_units.values())
    occupied = sum(v["occupied"] for v in per_prop_units.values())
    maintenance = sum(v["maintenance"] for v in per_prop_units.values())
    vacant = total - occupied - maintenance

    # six months of charged / outstanding / collected
    first = add_months(month, -5)
    series_data = monthly_series(owner_id, first, month)
    charged, outstanding_month, collected = series_data[month]

    # this month per property: expected, collected, expenses (one grouped query each)
    expected_rows = (db.session.query(Unit.property_id, func.coalesce(func.sum(RentCharge.amount), 0))
                     .select_from(RentCharge).join(Tenancy, Tenancy.id == RentCharge.tenancy_id)
                     .join(Unit, Unit.id == Tenancy.unit_id)
                     .filter(RentCharge.owner_id == owner_id, RentCharge.is_void.is_(False),
                             RentCharge.period_month == month).group_by(Unit.property_id).all())
    expected_by_prop = {pid: Decimal(v) for pid, v in expected_rows}
    collected_by_prop = collected_by_property(owner_id, month, month_end)
    expenses_by_prop = expenses_by_property(owner_id, month, month_end)

    overdue = overdue_items(owner_id, today)
    overdue_total = sum((i["_owed"] for i in overdue), ZERO)

    expiring = []
    for a, t_id, tenant_name, unit_label, property_name in (
            db.session.query(RentalAgreement, Tenancy.id, Tenant.full_name, Unit.label, Property.name)
            .join(Tenancy, Tenancy.id == RentalAgreement.tenancy_id).join(Tenant, Tenant.id == Tenancy.tenant_id)
            .join(Unit, Unit.id == Tenancy.unit_id).join(Property, Property.id == Unit.property_id)
            .filter(RentalAgreement.owner_id == owner_id, RentalAgreement.status == "active",
                    RentalAgreement.end_date >= today, RentalAgreement.end_date <= today + timedelta(days=60))
            .order_by(RentalAgreement.end_date).all()):
        expiring.append({"agreement_id": a.id, "tenancy_id": t_id, "tenant_name": tenant_name, "unit_label": unit_label,
                         "property_name": property_name, "end_date": a.end_date, "days_left": (a.end_date - today).days})

    open_filter = (MaintenanceRequest.owner_id == owner_id, MaintenanceRequest.status.in_(OPEN_REPAIRS))
    repairs = (db.session.query(MaintenanceRequest, Unit.label).join(Unit, Unit.id == MaintenanceRequest.unit_id)
               .filter(*open_filter).order_by(MaintenanceRequest.created_at.desc()).limit(5).all())
    open_count = MaintenanceRequest.query.filter(*open_filter).count()

    series = [{"month": m.strftime("%Y-%m"), "label": m.strftime("%b"), "charged": _m(ch), "collected": _m(col)}
              for m, (ch, _out, col) in series_data.items()]
    per_property = []
    for p in properties:
        counts = per_prop_units.get(p.id, {"available": 0, "occupied": 0, "maintenance": 0})
        n, occ = sum(counts.values()), counts["occupied"]
        per_property.append({"property_id": p.id, "name": p.name, "units": n, "occupied": occ,
                             "occupancy": round(occ * 100 / n, 1) if n else 0.0,
                             "expected": _m(expected_by_prop.get(p.id)), "collected": _m(collected_by_prop.get(p.id)),
                             "expenses": _m(expenses_by_prop.get(p.id))})
    return {
        "as_of": today, "month": month.strftime("%Y-%m"), "properties": len(properties),
        "units": {"total": total, "occupied": occupied, "vacant": vacant, "under_maintenance": maintenance},
        "occupancy_percent": round(occupied * 100 / total, 1) if total else 0.0,
        "this_month": {"expected": _m(charged), "collected": _m(collected), "outstanding": _m(outstanding_month),
                       "expenses": _m(sum(expenses_by_prop.values(), ZERO))},
        "overdue": {"count": len(overdue), "amount": _m(overdue_total),
                    "items": [{k: v for k, v in i.items() if not k.startswith("_")} for i in overdue[:8]]},
        "expiring_agreements": expiring,
        "open_repairs": {"count": open_count, "items": [
            {"id": r.id, "title": r.title, "status": r.status, "priority": r.priority, "unit_label": ul,
             "created_at": r.created_at} for r, ul in repairs]},
        "series": series, "per_property": per_property,
    }


# ---- reports ------------------------------------------------------------------------------
def property_income(owner_id, start, end):
    collected, expenses = collected_by_property(owner_id, start, end), expenses_by_property(owner_id, start, end)
    rows = []
    for p in Property.query.filter_by(owner_id=owner_id).order_by(Property.name).all():
        col, exp = collected.get(p.id, ZERO), expenses.get(p.id, ZERO)
        rows.append({"property_id": p.id, "property": p.name, "collected": _m(col), "expenses": _m(exp),
                     "net": _m(col - exp), "_net": col - exp})
    total_col = sum((Decimal(r["collected"]) for r in rows), ZERO)
    total_exp = sum((Decimal(r["expenses"]) for r in rows), ZERO)
    return rows, {"collected": _m(total_col), "expenses": _m(total_exp), "net": _m(total_col - total_exp)}


def arrears(owner_id, today):
    by_tenancy = {}
    for i in overdue_items(owner_id, today):
        row = by_tenancy.setdefault(i["tenancy_id"], {"tenancy_id": i["tenancy_id"], "tenant_name": i["tenant_name"],
                                                      "phone": i["phone"], "unit_label": i["unit_label"],
                                                      "property_name": i["property_name"], "owed": ZERO,
                                                      "oldest_due": i["due_date"], "max_days_overdue": 0})
        row["owed"] += i["_owed"]
        row["oldest_due"] = min(row["oldest_due"], i["due_date"])
        row["max_days_overdue"] = max(row["max_days_overdue"], i["days_overdue"])
    out = sorted(by_tenancy.values(), key=lambda r: -r["owed"])
    for r in out:
        r["owed"] = _m(r["owed"])
    return out
