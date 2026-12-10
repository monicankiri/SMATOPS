"""
The web pages: what a business owner sees in the browser.

Pages are rendered on the server with Jinja templates. All the real work
(checking input, risk levels, saving) is done by validators.py and
services.py, the same code the JSON API uses.
"""
import re
import secrets
from urllib.parse import urlparse

from flask import (Blueprint, abort, flash, redirect, render_template,
                   request, session, url_for)
from flask_login import current_user, login_required, login_user, logout_user

import ai
import services
import validators
from models import FOLLOW_UP_STATUSES, FOLLOW_UP_TYPES

web = Blueprint("web", __name__)


# ------------------------------------------------- CSRF protection (forms)

def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


@web.app_context_processor
def inject_helpers():
    return {
        "csrf_token": csrf_token,
        "FOLLOW_UP_TYPES": FOLLOW_UP_TYPES,
        "FOLLOW_UP_STATUSES": FOLLOW_UP_STATUSES,
    }


@web.before_request
def protect_forms():
    """Every form post must carry the secret token we put in the page."""
    if request.method == "POST":
        sent = request.form.get("csrf_token", "").encode("utf-8")
        expected = session.get("_csrf", "").encode("utf-8")
        if not sent or not secrets.compare_digest(sent, expected):
            abort(400)


@web.app_template_filter("wa_number")
def wa_number(phone):
    """Turn 0801 234 5678 or +234 801 234 5678 into 2348012345678 for wa.me links."""
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("0") and len(digits) == 11:
        digits = "234" + digits[1:]
    return digits


def _safe_next(target):
    """Only allow redirects to pages inside this app."""
    if target and target.startswith("/") and not target.startswith("//"):
        if not urlparse(target).netloc:
            return target
    return None


# ------------------------------------------------------------------ auth

@web.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("web.dashboard"))
    return redirect(url_for("web.login"))


@web.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("web.dashboard"))
    values, errors = {}, {}
    if request.method == "POST":
        values = request.form.to_dict()
        clean, errors = validators.validate_registration(values)
        if not errors:
            errors = services.username_or_email_taken(clean["username"], clean["email"])
        if not errors:
            user = services.create_user(clean)
            login_user(user)
            flash("Welcome to SmartOps. Add your first customer to get started.", "success")
            return redirect(url_for("web.dashboard"))
    return render_template("register.html", values=values, errors=errors)


@web.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("web.dashboard"))
    values, error = {}, None
    if request.method == "POST":
        values = {"username": request.form.get("username", "")}
        user = services.find_user_for_login(values["username"])
        if user and user.check_password(request.form.get("password", "")):
            login_user(user)
            return redirect(_safe_next(request.args.get("next")) or url_for("web.dashboard"))
        error = "Incorrect username or password."
    return render_template("login.html", values=values, error=error)


@web.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("web.login"))


# ------------------------------------------------------------- dashboard

@web.route("/dashboard")
@login_required
def dashboard():
    summary = services.dashboard_summary(current_user)
    due = services.due_customers(current_user)
    return render_template("dashboard.html", summary=summary, due=due[:12],
                           due_total=len(due), briefing=None)


@web.route("/dashboard/briefing", methods=["POST"])
@login_required
def dashboard_briefing():
    """Ask the AI for a short 'who to contact first' summary."""
    summary = services.dashboard_summary(current_user)
    due = services.due_customers(current_user)
    briefing = ai.generate_briefing(services.briefing_items(current_user))
    return render_template("dashboard.html", summary=summary, due=due[:12],
                           due_total=len(due), briefing=briefing)


# ------------------------------------------------------------- customers

@web.route("/customers")
@login_required
def customers():
    level = (request.args.get("risk") or "").upper()
    if level not in ("HIGH", "MEDIUM", "HEALTHY"):
        level = ""
    query = (request.args.get("q") or "").strip()
    rows = services.list_customers(current_user, level or None, query or None)
    return render_template("customers.html", customers=rows, level=level, query=query)


@web.route("/customers/new", methods=["GET", "POST"])
@login_required
def customer_new():
    values, errors = {}, {}
    if request.method == "POST":
        values = request.form.to_dict()
        clean, errors = validators.validate_customer(values, creating=True)
        if not errors:
            customer = services.create_customer(current_user, clean)
            flash(f"{customer.name} added.", "success")
            return redirect(url_for("web.customer_detail", customer_id=customer.id))
    return render_template("customer_form.html", values=values, errors=errors, customer=None)


def _customer_or_404(customer_id):
    customer = services.get_customer(current_user, customer_id)
    if customer is None:
        abort(404)
    return customer


@web.route("/customers/<int:customer_id>")
@login_required
def customer_detail(customer_id):
    customer = _customer_or_404(customer_id)
    return render_template("customer_detail.html", customer=customer,
                           suggestion=None, errors={}, values={})


@web.route("/customers/<int:customer_id>/edit", methods=["GET", "POST"])
@login_required
def customer_edit(customer_id):
    customer = _customer_or_404(customer_id)
    values, errors = {}, {}
    if request.method == "POST":
        values = request.form.to_dict()
        clean, errors = validators.validate_customer(values, creating=False)
        if not errors:
            services.update_customer(customer, clean)
            flash("Changes saved.", "success")
            return redirect(url_for("web.customer_detail", customer_id=customer.id))
    return render_template("customer_form.html", values=values, errors=errors, customer=customer)


@web.route("/customers/<int:customer_id>/delete", methods=["POST"])
@login_required
def customer_delete(customer_id):
    customer = _customer_or_404(customer_id)
    name = customer.name
    services.delete_customer(customer)
    flash(f"{name} deleted.", "info")
    return redirect(url_for("web.customers"))


@web.route("/customers/<int:customer_id>/suggest", methods=["POST"])
@login_required
def customer_suggest(customer_id):
    """Write a follow-up message, then show it on the customer's page."""
    customer = _customer_or_404(customer_id)
    days, level = customer.assessment()
    tone = request.form.get("tone", ai.DEFAULT_TONE)
    suggestion = ai.generate_followup(customer.name, customer.request, days, level, tone)
    return render_template("customer_detail.html", customer=customer,
                           suggestion=suggestion, errors={}, values={})


# ------------------------------------------------------------ follow-ups

@web.route("/customers/<int:customer_id>/followups", methods=["POST"])
@login_required
def followup_create(customer_id):
    customer = _customer_or_404(customer_id)
    values = request.form.to_dict()
    clean, errors = validators.validate_followup(values)
    if errors:
        return render_template("customer_detail.html", customer=customer,
                               suggestion=None, errors=errors, values=values), 400
    services.log_followup(current_user, customer, clean)
    flash("Follow-up saved.", "success")
    return redirect(url_for("web.customer_detail", customer_id=customer.id))


@web.route("/followups/<int:followup_id>/complete", methods=["POST"])
@login_required
def followup_complete(followup_id):
    followup = services.get_followup(current_user, followup_id)
    if followup is None:
        abort(404)
    services.update_followup(followup, {"status": "Completed"})
    flash("Marked as completed.", "success")
    return redirect(url_for("web.customer_detail", customer_id=followup.customer_id))
