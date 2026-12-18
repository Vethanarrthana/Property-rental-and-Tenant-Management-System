import csv
import io
from datetime import date
from decimal import Decimal

from flask import Blueprint, Response, g, jsonify, request

from .. import utils
from ..errors import ApiError, Conflict
from ..extensions import db
from ..models import AuditLog, Expense, Property, Unit
from ..schemas import ExpenseSchema, ExpenseUpdateSchema
from ..security import audit, get_owned_or_404, roles_required
from ..services import ledger, reporting
from ..utils import paginate

bp = Blueprint("reports", __name__, url_prefix="/api")


def _month(value, name):
    try:
        y, m = value.split("-")
        return ledger.month_start(date(int(y), int(m), 1))
    except (ValueError, AttributeError):
        raise ApiError(422, "validation_error", f"{name} must look like 2026-11.", {name: [f"{name} must look like 2026-11."]})


def _safe(v):
    v = "" if v is None else str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def _csv(filename, header, rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    for r in rows:
        w.writerow([_safe(x) for x in r])
    return Response(buf.getvalue(), mimetype="text/csv", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _range():
    today = utils.today_ist()
    start = _month(request.args.get("from"), "from") if request.args.get("from") else ledger.month_start(today)
    end = _month(request.args.get("to"), "to") if request.args.get("to") else ledger.month_start(today)
    if end < start:
        raise ApiError(422, "validation_error", "The end month is before the start month.", {"to": ["Choose a later month."]})
    if (end.year - start.year) * 12 + end.month - start.month > 36:
        raise ApiError(422, "validation_error", "Choose a range of up to 3 years.", {"to": ["Choose a range of up to 3 years."]})
    return start, ledger.month_end(end)


# ---- dashboard -------------------------------------------------------------------
@bp.get("/dashboard")
@roles_required("owner")
def dashboard():
    return jsonify(reporting.dashboard(g.user.id, utils.today_ist()))


# ---- reports -------------------------------------------------------------------------
@bp.get("/reports/property-income")
@roles_required("owner")
def property_income():
    start, end = _range()
    rows, totals = reporting.property_income(g.user.id, start, end)
    return jsonify({"from": start, "to": end, "rows": [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows],
                    "totals": totals})


@bp.get("/reports/property-income.csv")
@roles_required("owner")
def property_income_csv():
    start, end = _range()
    rows, totals = reporting.property_income(g.user.id, start, end)
    body = [(r["property"], r["collected"], r["expenses"], r["net"]) for r in rows]
    body.append(("TOTAL", totals["collected"], totals["expenses"], totals["net"]))
    return _csv(f"property-income-{start:%Y-%m}-to-{end:%Y-%m}.csv",
                ["Property", "Rent collected", "Expenses", "Net"], body)


@bp.get("/reports/arrears")
@roles_required("owner")
def arrears():
    return jsonify({"items": reporting.arrears(g.user.id, utils.today_ist())})


@bp.get("/reports/arrears.csv")
@roles_required("owner")
def arrears_csv():
    rows = reporting.arrears(g.user.id, utils.today_ist())
    return _csv(f"arrears-{utils.today_ist():%Y-%m-%d}.csv",
                ["Tenant", "Phone", "Property", "Unit", "Amount owed", "Oldest due", "Max days overdue"],
                [(r["tenant_name"], r["phone"], r["property_name"], r["unit_label"], r["owed"],
                  r["oldest_due"].isoformat(), r["max_days_overdue"]) for r in rows])


# ---- expenses ------------------------------------------------------------------------
def _expense_dict(e, property_name, unit_label):
    return {"id": e.id, "property_id": e.property_id, "property_name": property_name, "unit_id": e.unit_id,
            "unit_label": unit_label, "category": e.category, "amount": e.amount, "spent_on": e.spent_on,
            "note": e.note, "maintenance_request_id": e.maintenance_request_id,
            "is_from_repair": e.maintenance_request_id is not None}


@bp.get("/expenses")
@roles_required("owner")
def list_expenses():
    q = (db.session.query(Expense, Property.name, Unit.label)
         .join(Property, Property.id == Expense.property_id)
         .outerjoin(Unit, Unit.id == Expense.unit_id).filter(Expense.owner_id == g.user.id))
    if pid := request.args.get("property_id", type=int):
        q = q.filter(Expense.property_id == pid)
    if request.args.get("from") or request.args.get("to"):
        start, end = _range()
        q = q.filter(Expense.spent_on >= start, Expense.spent_on <= end)
    q = q.order_by(Expense.spent_on.desc(), Expense.id.desc())
    page = paginate(q, lambda row: row)
    page["items"] = [_expense_dict(e, pn, ul) for e, pn, ul in page["items"]]
    page["total_amount"] = _total_expenses(q)
    return jsonify(page)


def _total_expenses(q):
    total = Decimal("0.00")
    for row in q.with_entities(Expense.amount).all():
        total += Decimal(row[0])
    return f"{total:.2f}"


@bp.post("/expenses")
@roles_required("owner")
def create_expense():
    data = ExpenseSchema().load(request.get_json(silent=True) or {})
    prop = get_owned_or_404(Property, data["property_id"], "Property")
    if data.get("unit_id"):
        unit = get_owned_or_404(Unit, data["unit_id"], "Unit")
        if unit.property_id != prop.id:
            raise ApiError(422, "validation_error", "That unit is not in this property.", {"unit_id": ["That unit is not in this property."]})
    e = Expense(owner_id=g.user.id, property_id=prop.id, unit_id=data.get("unit_id"), category=data["category"],
                amount=data["amount"], spent_on=data["spent_on"], note=data.get("note"))
    db.session.add(e)
    db.session.flush()
    audit("expense.create", "expense", e.id, {"amount": str(e.amount), "category": e.category})
    db.session.commit()
    return jsonify({"expense": _expense_dict(e, prop.name, db.session.get(Unit, e.unit_id).label if e.unit_id else None)}), 201


@bp.patch("/expenses/<int:expense_id>")
@roles_required("owner")
def update_expense(expense_id):
    e = get_owned_or_404(Expense, expense_id, "Expense")
    if e.maintenance_request_id is not None:
        raise Conflict("This cost came from a repair. Change it on the repair so the two stay in step.")
    data = ExpenseUpdateSchema().load(request.get_json(silent=True) or {})
    for k, v in data.items():
        setattr(e, k, v)
    audit("expense.update", "expense", e.id, {"fields": list(data)})
    db.session.commit()
    prop = db.session.get(Property, e.property_id)
    return jsonify({"expense": _expense_dict(e, prop.name, db.session.get(Unit, e.unit_id).label if e.unit_id else None)})


# ---- activity log ----------------------------------------------------------------------
@bp.get("/activity")
@roles_required("owner")
def my_activity():
    """Changes made from your account (payments, voids, renewals, repairs...), newest first."""
    q = AuditLog.query.filter(AuditLog.actor_id == g.user.id).order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    return jsonify(paginate(q, lambda a: {"id": a.id, "action": a.action, "entity": a.entity, "entity_id": a.entity_id,
                                          "detail": a.detail, "created_at": a.created_at}))
