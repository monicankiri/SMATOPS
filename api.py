"""
The JSON API: 13 endpoints, as outlined in Section 7 of the report.

    Auth        POST /api/auth/register, /api/auth/login, /api/auth/logout
    Customers   GET/POST /api/customers
                GET/PUT/DELETE /api/customers/<id>
                POST /api/customers/<id>/suggest      (AI message)
    Follow-ups  GET/POST /api/followups
                GET /api/followups/due
                PUT /api/followups/<id>
    Dashboard   GET /api/dashboard/summary

Login uses a secure session cookie. Every response is JSON.
"""
from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required, login_user, logout_user

import ai
import services
import validators
from models import FollowUp

api = Blueprint("api", __name__, url_prefix="/api")


@api.before_request
def require_json_bodies():
    """State-changing calls must send JSON.

    Browsers cannot send cross-site JSON without permission, so this also
    blocks forged requests from other websites.
    """
    if request.method in ("POST", "PUT") and request.content_length:
        if not request.is_json:
            return jsonify(error="Send JSON with Content-Type: application/json."), 415


def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


def _bad_request(errors, status=400):
    return jsonify(error="Please fix the highlighted fields.", fields=errors), status


# ---------------------------------------------------------------- auth

@api.post("/auth/register")
def register():
    data = _body()
    if data is None:
        return jsonify(error="Request body must be a JSON object."), 400
    clean, errors = validators.validate_registration(data)
    if not errors:
        errors = services.username_or_email_taken(clean["username"], clean["email"])
        if errors:
            return _bad_request(errors, 409)
    if errors:
        return _bad_request(errors)
    user = services.create_user(clean)
    login_user(user)
    return jsonify(user=user.to_dict()), 201


@api.post("/auth/login")
def login():
    data = _body()
    if data is None:
        return jsonify(error="Request body must be a JSON object."), 400
    user = services.find_user_for_login(data.get("username") or data.get("email"))
    password = data.get("password")
    if user is None or not isinstance(password, str) or not user.check_password(password):
        return jsonify(error="Incorrect username or password."), 401
    login_user(user)
    return jsonify(user=user.to_dict())


@api.post("/auth/logout")
@login_required
def logout():
    logout_user()
    return jsonify(message="Logged out.")


# ----------------------------------------------------------- customers

@api.get("/customers")
@login_required
def customers_list():
    level = (request.args.get("risk") or "").upper() or None
    if level and level not in ("HIGH", "MEDIUM", "HEALTHY"):
        return jsonify(error="risk must be HIGH, MEDIUM or HEALTHY."), 400
    customers = services.list_customers(current_user, level, request.args.get("q"))
    return jsonify(customers=[c.to_dict() for c in customers], count=len(customers))


@api.post("/customers")
@login_required
def customers_create():
    data = _body()
    if data is None:
        return jsonify(error="Request body must be a JSON object."), 400
    clean, errors = validators.validate_customer(data, creating=True)
    if errors:
        return _bad_request(errors)
    customer = services.create_customer(current_user, clean)
    return jsonify(customer=customer.to_dict()), 201


@api.get("/customers/<int:customer_id>")
@login_required
def customers_get(customer_id):
    customer = services.get_customer(current_user, customer_id)
    if customer is None:
        return jsonify(error="Customer not found."), 404
    payload = customer.to_dict()
    payload["followups"] = [f.to_dict() for f in customer.followups]
    return jsonify(customer=payload)


@api.put("/customers/<int:customer_id>")
@login_required
def customers_update(customer_id):
    customer = services.get_customer(current_user, customer_id)
    if customer is None:
        return jsonify(error="Customer not found."), 404
    data = _body()
    if data is None:
        return jsonify(error="Request body must be a JSON object."), 400
    clean, errors = validators.validate_customer(data, creating=False)
    if errors:
        return _bad_request(errors)
    services.update_customer(customer, clean)
    return jsonify(customer=customer.to_dict())


@api.delete("/customers/<int:customer_id>")
@login_required
def customers_delete(customer_id):
    customer = services.get_customer(current_user, customer_id)
    if customer is None:
        return jsonify(error="Customer not found."), 404
    services.delete_customer(customer)
    return jsonify(message="Customer deleted.")


@api.post("/customers/<int:customer_id>/suggest")
@login_required
def customers_suggest(customer_id):
    customer = services.get_customer(current_user, customer_id)
    if customer is None:
        return jsonify(error="Customer not found."), 404
    days, level = customer.assessment()
    data = request.get_json(silent=True)
    tone = data.get("tone", ai.DEFAULT_TONE) if isinstance(data, dict) else ai.DEFAULT_TONE
    result = ai.generate_followup(customer.name, customer.request, days, level, tone)
    return jsonify(customer_id=customer.id, risk_level=level, days_inactive=days, **result)


# ----------------------------------------------------------- follow-ups

@api.get("/followups")
@login_required
def followups_list():
    customer_id = request.args.get("customer_id", type=int)
    status = request.args.get("status")
    followups = services.list_followups(current_user, customer_id, status)
    return jsonify(followups=[f.to_dict() for f in followups], count=len(followups))


@api.get("/followups/due")
@login_required
def followups_due():
    due = services.due_customers(current_user)
    return jsonify(customers=[c.to_dict() for c in due], count=len(due))


@api.post("/followups")
@login_required
def followups_create():
    data = _body()
    if data is None:
        return jsonify(error="Request body must be a JSON object."), 400
    customer_id = data.get("customer_id")
    customer = None
    if isinstance(customer_id, int) and not isinstance(customer_id, bool):
        customer = services.get_customer(current_user, customer_id)
    if customer is None:
        return _bad_request({"customer_id": "Choose one of your customers."}, 404)
    clean, errors = validators.validate_followup(data)
    if errors:
        return _bad_request(errors)
    followup = services.log_followup(current_user, customer, clean)
    return jsonify(followup=followup.to_dict(), customer=customer.to_dict()), 201


@api.put("/followups/<int:followup_id>")
@login_required
def followups_update(followup_id):
    followup = services.get_followup(current_user, followup_id)
    if followup is None:
        return jsonify(error="Follow-up not found."), 404
    data = _body()
    if data is None:
        return jsonify(error="Request body must be a JSON object."), 400
    clean, errors = validators.validate_followup_update(data)
    if errors:
        return _bad_request(errors)
    services.update_followup(followup, clean)
    return jsonify(followup=followup.to_dict())


# ------------------------------------------------------------ dashboard

@api.get("/dashboard/summary")
@login_required
def dashboard_summary():
    return jsonify(services.dashboard_summary(current_user))
