"""Query budgets. The database can be far away, so each query costs a network round trip. These tests fail
if a page starts making many more queries than it should (for example one query per row)."""
from datetime import date

import pytest
from sqlalchemy import event

from app import utils
from app.extensions import db
from .conftest import auth_headers, make_user
from .test_rent import new_tenancy, pay


@pytest.fixture()
def clock(monkeypatch):
    monkeypatch.setattr(utils, "today_ist", lambda: date(2026, 11, 15))


@pytest.fixture()
def counter(app):
    state = {"n": 0}
    with app.app_context():
        engine = db.engine

    def count(conn, cur, stmt, params, ctx, many):
        state["n"] += 1

    event.listen(engine, "before_cursor_execute", count)
    yield state
    event.remove(engine, "before_cursor_execute", count)


def busy_owner(client, h, tenants):
    ids = []
    for n in range(1, tenants + 1):
        ids.append(new_tenancy(client, h, n=n, move_in="2026-06-01"))
    for tid in ids[: tenants // 2]:
        pay(client, h, tid, 12000, "2026-06-10")
    return ids


def used(client, counter, path, h):
    counter["n"] = 0
    r = client.get(path, headers=h)
    assert r.status_code == 200, r.get_json()
    return counter["n"]


def test_query_count_does_not_grow_with_the_number_of_tenants(client, owner_a, clock, counter):
    busy_owner(client, owner_a, 4)
    small = {p: used(client, counter, p, owner_a) for p in ("/api/dashboard", "/api/reports/arrears", "/api/rent/charges?month=2026-11")}
    for n in range(5, 13):
        new_tenancy(client, owner_a, n=n, move_in="2026-06-01")
    large = {p: used(client, counter, p, owner_a) for p in small}
    for path in small:
        assert large[path] <= small[path] + 2, f"{path} grew from {small[path]} to {large[path]} queries with 3x the tenants"


def test_pages_stay_within_a_small_query_budget(client, owner_a, clock, counter):
    busy_owner(client, owner_a, 10)
    budgets = {"/api/dashboard": 20, "/api/reports/arrears": 6, "/api/reports/property-income?from=2026-06&to=2026-11": 8,
               "/api/rent/charges?month=2026-11": 14, "/api/rent/charges?overdue=true": 14, "/api/properties": 8,
               "/api/tenants": 8, "/api/agreements": 8, "/api/maintenance": 8, "/api/auth/me": 2}
    for path, limit in budgets.items():
        n = used(client, counter, path, owner_a)
        assert n <= limit, f"{path} used {n} queries (limit {limit})"


def test_signed_in_user_is_loaded_once_per_request(client, owner_a, counter):
    assert used(client, counter, "/api/auth/me", owner_a) == 1


def test_rent_page_does_no_extra_work_when_charges_already_exist(client, owner_a, clock, counter):
    busy_owner(client, owner_a, 6)
    client.get("/api/rent/charges?month=2026-11", headers=owner_a)  # creates anything missing
    first = used(client, counter, "/api/rent/charges?month=2026-11", owner_a)
    second = used(client, counter, "/api/rent/charges?month=2026-11", owner_a)
    assert second == first  # steady state: no inserts, no allocation work
