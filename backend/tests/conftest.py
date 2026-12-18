import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db as _db
from app.models import User
from app.security import hash_password


@pytest.fixture(scope="session")
def app():
    app = create_app(TestConfig)
    with app.app_context():
        _db.drop_all()
        _db.create_all()
    yield app
    with app.app_context():
        _db.session.remove()
        _db.drop_all()


@pytest.fixture(autouse=True)
def clean_db(app):
    """Each test starts with empty tables."""
    yield
    with app.app_context():
        _db.session.remove()
        for table in reversed(_db.metadata.sorted_tables):
            _db.session.execute(table.delete())
        _db.session.commit()


@pytest.fixture()
def client(app):
    return app.test_client()


PASSWORD = "Passw0rd!x"


def make_user(app, email, role="owner", active=True):
    with app.app_context():
        u = User(email=email, password_hash=hash_password(PASSWORD), full_name=email.split("@")[0].title(),
                 phone="9876543210", role=role, is_active=active)
        _db.session.add(u)
        _db.session.commit()
        return u.id


def login(client, email, password=PASSWORD):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    return r


def auth_headers(client, email):
    r = login(client, email)
    assert r.status_code == 200, r.get_json()
    return {"Authorization": f"Bearer {r.get_json()['access_token']}"}


@pytest.fixture()
def owner_a(app, client):
    make_user(app, "a@example.com")
    return auth_headers(client, "a@example.com")


@pytest.fixture()
def owner_b(app, client):
    make_user(app, "b@example.com")
    return auth_headers(client, "b@example.com")


PROPERTY = {
    "name": "Green Villa", "address_line": "12 Cross Cut Road", "city": "Coimbatore", "state": "Tamil Nadu",
    "pincode": "641004", "property_type": "house",
    "units": [{"label": "Whole house", "bedrooms": 2, "bathrooms": 2, "monthly_rent": "12000", "security_deposit": "60000"}],
}
