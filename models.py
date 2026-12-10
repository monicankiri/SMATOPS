"""
The database: three tables, as designed in the project report.

    User      -> a business owner who logs in
    Customer  -> one of that owner's customers
    FollowUp  -> one follow-up the owner did (or planned) for a customer

Every Customer belongs to exactly one User, and every FollowUp belongs to
one Customer, so owners only ever see their own data.
"""
import bcrypt
from flask import current_app
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy

import risk

db = SQLAlchemy()

FOLLOW_UP_TYPES = ("call", "sms", "email", "whatsapp")
FOLLOW_UP_STATUSES = ("Pending", "Completed", "No Response")


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)  # bcrypt hash, never plain text
    created_at = db.Column(db.DateTime, default=risk.utcnow, nullable=False)

    customers = db.relationship(
        "Customer", backref="owner", lazy=True, cascade="all, delete-orphan"
    )

    def set_password(self, plain):
        hashed = bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt())
        self.password = hashed.decode("utf-8")

    def check_password(self, plain):
        try:
            return bcrypt.checkpw(plain.encode("utf-8"), self.password.encode("utf-8"))
        except ValueError:
            return False

    def to_dict(self):
        return {"id": self.id, "username": self.username, "email": self.email}


class Customer(db.Model):
    __tablename__ = "customers"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30))
    email = db.Column(db.String(120))
    request = db.Column(db.String(200))  # what they bought / asked for
    last_contacted = db.Column(db.DateTime, default=risk.utcnow, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    followups = db.relationship(
        "FollowUp",
        backref="customer",
        lazy=True,
        cascade="all, delete-orphan",
        order_by="FollowUp.follow_up_date.desc()",
    )

    # --- risk helpers: thresholds come from app config so they can change later
    def _thresholds(self):
        cfg = current_app.config
        return cfg["RISK_HIGH_DAYS"], cfg["RISK_MEDIUM_DAYS"]

    def assessment(self, now=None):
        high, medium = self._thresholds()
        return risk.assess(self.last_contacted, now, high, medium)

    @property
    def days_inactive(self):
        return self.assessment()[0]

    @property
    def risk_level(self):
        return self.assessment()[1]

    def to_dict(self):
        days, level = self.assessment()
        return {
            "id": self.id,
            "name": self.name,
            "phone": self.phone,
            "email": self.email,
            "request": self.request,
            "last_contacted": self.last_contacted.isoformat(),
            "days_inactive": days,
            "risk_level": level,
        }


class FollowUp(db.Model):
    __tablename__ = "follow_ups"

    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    follow_up_date = db.Column(db.DateTime, default=risk.utcnow, nullable=False)
    follow_up_type = db.Column(db.String(50), nullable=False)  # call / sms / email / whatsapp
    status = db.Column(db.String(30), nullable=False, default="Pending")
    notes = db.Column(db.Text)
    ai_suggested = db.Column(db.Boolean, default=False, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "customer_id": self.customer_id,
            "follow_up_date": self.follow_up_date.isoformat(),
            "follow_up_type": self.follow_up_type,
            "status": self.status,
            "notes": self.notes,
            "ai_suggested": self.ai_suggested,
        }
