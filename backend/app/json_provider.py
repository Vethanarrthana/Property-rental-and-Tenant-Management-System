from datetime import date, datetime
from decimal import Decimal

from flask.json.provider import DefaultJSONProvider


class AppJSONProvider(DefaultJSONProvider):
    """Money is serialised as a string ("12000.00") so it never passes through a float.
    Dates and times are ISO 8601 (timestamps are UTC)."""
    sort_keys = False

    @staticmethod
    def default(o):
        if isinstance(o, Decimal):
            return format(o, "f")
        if isinstance(o, (datetime, date)):
            return o.isoformat()
        return DefaultJSONProvider.default(o)
