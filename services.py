"""
The things the app *does*, in one place.

Both the web pages (web.py) and the JSON API (api.py) call these
functions, so the rules live in exactly one place and the two can never
drift apart.
"""
import risk
from models import Customer, FollowUp, User, db

# Logging one of these means "we actually reached out", so the customer's
# quiet-days clock starts again. A Pending follow-up is only a plan.
CLOCK_RESETTING_STATUSES = ("Completed", "No Response")

LEVEL_ORDER = {risk.HIGH: 0, risk.MEDIUM: 1, risk.HEALTHY: 2}


def create_user(clean):
    user = User(username=clean["username"], email=clean["email"])
    user.set_password(clean["password"])
    db.session.add(user)
    db.session.commit()
    return user


def username_or_email_taken(username, email):
    """Return a dict of field errors if either is already registered."""
    errors = {}
    if User.query.filter(db.func.lower(User.username) == username.lower()).first():
        errors["username"] = "That username is taken."
    if User.query.filter_by(email=email).first():
        errors["email"] = "An account with that email already exists."
    return errors


def find_user_for_login(identifier):
    identifier = (identifier or "").strip()
    if not identifier:
        return None
    return User.query.filter(
        (db.func.lower(User.username) == identifier.lower())
        | (User.email == identifier.lower())
    ).first()


def get_customer(user, customer_id):
    """A customer, but only if it belongs to this user."""
    return Customer.query.filter_by(id=customer_id, user_id=user.id).first()


def list_customers(user, level=None, query=None):
    q = Customer.query.filter_by(user_id=user.id)
    if query:
        like = f"%{query.strip()}%"
        q = q.filter(
            Customer.name.ilike(like)
            | Customer.request.ilike(like)
            | Customer.phone.ilike(like)
        )
    customers = q.all()
    if level:
        customers = [c for c in customers if c.risk_level == level]
    # Most urgent first: HIGH before MEDIUM before HEALTHY, then longest quiet.
    customers.sort(key=lambda c: (LEVEL_ORDER[c.risk_level], -c.days_inactive, c.name.lower()))
    return customers


def due_customers(user):
    """Everyone who needs a follow-up: HIGH and MEDIUM, most urgent first."""
    return [c for c in list_customers(user) if c.risk_level != risk.HEALTHY]


def create_customer(user, clean):
    customer = Customer(user_id=user.id, **clean)
    if customer.last_contacted is None:
        customer.last_contacted = risk.utcnow()
    db.session.add(customer)
    db.session.commit()
    return customer


def update_customer(customer, clean):
    for field, value in clean.items():
        setattr(customer, field, value)
    db.session.commit()
    return customer


def delete_customer(customer):
    db.session.delete(customer)
    db.session.commit()


def log_followup(user, customer, clean):
    followup = FollowUp(customer_id=customer.id, user_id=user.id, **clean)
    db.session.add(followup)
    if clean["status"] in CLOCK_RESETTING_STATUSES:
        customer.last_contacted = risk.utcnow()
    db.session.commit()
    return followup


def get_followup(user, followup_id):
    return FollowUp.query.filter_by(id=followup_id, user_id=user.id).first()


def list_followups(user, customer_id=None, status=None):
    q = FollowUp.query.filter_by(user_id=user.id)
    if customer_id is not None:
        q = q.filter_by(customer_id=customer_id)
    if status:
        q = q.filter_by(status=status)
    return q.order_by(FollowUp.follow_up_date.desc()).all()


def update_followup(followup, clean):
    for field, value in clean.items():
        setattr(followup, field, value)
    if clean.get("status") in CLOCK_RESETTING_STATUSES:
        followup.customer.last_contacted = risk.utcnow()
    db.session.commit()
    return followup


def briefing_items(user, limit=5):
    """The facts the AI briefing is allowed to see: first name, request, days."""
    import ai
    return [
        {"first_name": ai.first_name(c.name), "request": c.request, "days": c.days_inactive}
        for c in due_customers(user)[:limit]
    ]


def dashboard_summary(user):
    customers = list_customers(user)
    summary = risk.summarize(c.risk_level for c in customers)
    summary["pending_followups"] = FollowUp.query.filter_by(
        user_id=user.id, status="Pending"
    ).count()
    return summary
