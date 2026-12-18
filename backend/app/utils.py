from flask import request


def paginate(query, serializer):
    """Applies ?page=&per_page= (max 100) and returns the standard list envelope."""
    try:
        page = max(int(request.args.get("page", 1)), 1)
        per_page = min(max(int(request.args.get("per_page", 20)), 1), 100)
    except ValueError:
        page, per_page = 1, 20
    total = query.count()
    rows = query.offset((page - 1) * per_page).limit(per_page).all()
    return {"items": [serializer(r) for r in rows], "total": total, "page": page, "per_page": per_page}


def like_escape(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def today_ist():
    """Today's date in India. Used for 'overdue', 'expired' and 'future date' checks.
    India has no daylight saving, so a fixed +05:30 offset is exact and needs no timezone database
    (some Windows Python installs do not have one)."""
    from datetime import datetime, timedelta, timezone
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
