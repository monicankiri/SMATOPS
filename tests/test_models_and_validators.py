from datetime import timedelta

import risk
import validators
from models import Customer, User, db


def test_password_is_hashed_not_stored_plain(app):
    with app.app_context():
        user = User(username="a", email="a@example.com")
        user.set_password("mypassword1")
        assert user.password != "mypassword1"
        assert user.password.startswith("$2")  # bcrypt marker
        assert user.check_password("mypassword1")
        assert not user.check_password("wrong-password")


def test_customer_risk_from_last_contacted(app):
    with app.app_context():
        c = Customer(name="Emeka", user_id=1,
                     last_contacted=risk.utcnow() - timedelta(days=28))
        assert c.days_inactive == 28
        assert c.risk_level == "HIGH"
        assert c.to_dict()["risk_level"] == "HIGH"


def test_customer_thresholds_follow_app_config(app):
    app.config["RISK_HIGH_DAYS"] = 30
    with app.app_context():
        c = Customer(name="Emeka", user_id=1,
                     last_contacted=risk.utcnow() - timedelta(days=20))
        assert c.risk_level == "MEDIUM"


# ---- registration
def test_registration_valid():
    clean, errors = validators.validate_registration(
        {"username": "monica_1", "email": "Monica@Example.com", "password": "longenough"})
    assert not errors
    assert clean["email"] == "monica@example.com"


def test_registration_rejects_bad_input():
    _, errors = validators.validate_registration(
        {"username": "a b", "email": "nope", "password": "short"})
    assert set(errors) == {"username", "email", "password"}


def test_registration_rejects_password_over_72_bytes():
    _, errors = validators.validate_registration(
        {"username": "monica", "email": "m@example.com", "password": "x" * 73})
    assert "password" in errors


def test_registration_rejects_non_text_values():
    _, errors = validators.validate_registration(
        {"username": ["x"], "email": {"a": 1}, "password": 12345678})
    assert set(errors) == {"username", "email", "password"}


# ---- customers
def test_customer_requires_name():
    _, errors = validators.validate_customer({"name": "  "})
    assert "name" in errors


def test_customer_blank_optionals_become_none():
    clean, errors = validators.validate_customer({"name": "Emeka", "phone": "", "email": ""})
    assert not errors
    assert clean["phone"] is None and clean["email"] is None


def test_customer_bad_phone_and_email():
    _, errors = validators.validate_customer({"name": "E", "phone": "abc", "email": "x@y"})
    assert set(errors) == {"phone", "email"}


def test_customer_last_contacted_parsing():
    clean, errors = validators.validate_customer({"name": "E", "last_contacted": "2026-01-05"})
    assert not errors and clean["last_contacted"].year == 2026
    _, errors = validators.validate_customer({"name": "E", "last_contacted": "yesterday"})
    assert "last_contacted" in errors


def test_customer_last_contacted_cannot_be_future():
    future = (risk.utcnow() + timedelta(days=3)).strftime("%Y-%m-%d")
    _, errors = validators.validate_customer({"name": "E", "last_contacted": future})
    assert "last_contacted" in errors


def test_customer_update_only_checks_sent_fields():
    clean, errors = validators.validate_customer({"phone": "0803 111 2222"}, creating=False)
    assert not errors and list(clean) == ["phone"]


# ---- follow-ups
def test_followup_valid_and_defaults():
    clean, errors = validators.validate_followup({"follow_up_type": "WhatsApp"})
    assert not errors
    assert clean["follow_up_type"] == "whatsapp"
    assert clean["status"] == "Pending"
    assert clean["ai_suggested"] is False


def test_followup_rejects_unknown_type_and_status():
    _, errors = validators.validate_followup({"follow_up_type": "pigeon", "status": "Maybe"})
    assert set(errors) == {"follow_up_type", "status"}


def test_followup_ai_flag_from_form_value():
    clean, _ = validators.validate_followup({"follow_up_type": "sms", "ai_suggested": "1"})
    assert clean["ai_suggested"] is True
    clean, _ = validators.validate_followup({"follow_up_type": "sms", "ai_suggested": ""})
    assert clean["ai_suggested"] is False


def test_followup_update_needs_something():
    _, errors = validators.validate_followup_update({})
    assert errors
