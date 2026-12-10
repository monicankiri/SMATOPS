import os
import sys
from datetime import timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import risk  # noqa: E402
from app import create_app  # noqa: E402
from models import Customer, db  # noqa: E402


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}",
    })
    yield app
    with app.app_context():
        db.session.remove()


@pytest.fixture
def client(app):
    return app.test_client()


def register(client, username="monica", email="monica@example.com", password="strongpass1"):
    return client.post("/api/auth/register", json={
        "username": username, "email": email, "password": password,
    })


@pytest.fixture
def auth(client):
    """A client that is registered and logged in through the API."""
    assert register(client).status_code == 201
    return client


@pytest.fixture
def other_client(app):
    c = app.test_client()
    assert register(c, "bola", "bola@example.com").status_code == 201
    return c


def add_customer(client, name="Emeka Okafor", days=0, **extra):
    """Create a customer through the API, `days` quiet."""
    payload = {"name": name, "phone": "0803 111 2222", "request": "Wedding cake"}
    payload.update(extra)
    res = client.post("/api/customers", json=payload)
    assert res.status_code == 201, res.get_json()
    cid = res.get_json()["customer"]["id"]
    if days:
        set_days_quiet(client.application, cid, days)
    return cid


def set_days_quiet(app, customer_id, days):
    with app.app_context():
        customer = db.session.get(Customer, customer_id)
        customer.last_contacted = risk.utcnow() - timedelta(days=days)
        db.session.commit()
