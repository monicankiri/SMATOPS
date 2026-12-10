"""
Input checking, shared by the web pages and the JSON API.

Rule of thumb: never trust what arrives from a form or an API call.
Every function here takes raw data and returns (clean_data, errors).
If `errors` is not empty, nothing should be saved.
"""
import re
from datetime import datetime

import risk
from models import FOLLOW_UP_STATUSES, FOLLOW_UP_TYPES

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[0-9+()\-\s]{6,30}$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{3,80}$")


def _text(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value).strip()
    return None  # lists, dicts, booleans etc. are not valid text


def _parse_date(value):
    """Accept 'YYYY-MM-DD' or a full ISO datetime. Returns datetime or None."""
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def validate_registration(data):
    errors, clean = {}, {}

    username = _text(data.get("username"))
    email = _text(data.get("email"))
    password = data.get("password")

    if username is None or not USERNAME_RE.match(username):
        errors["username"] = "Use 3-80 letters, numbers, dots, dashes or underscores."
    else:
        clean["username"] = username

    if email is None or len(email) > 120 or not EMAIL_RE.match(email):
        errors["email"] = "Enter a valid email address."
    else:
        clean["email"] = email.lower()

    if not isinstance(password, str) or len(password) < 8:
        errors["password"] = "Password must be at least 8 characters."
    elif len(password.encode("utf-8")) > 72:
        errors["password"] = "Password is too long (72 bytes maximum)."
    else:
        clean["password"] = password

    return clean, errors


def validate_customer(data, creating=True):
    """Check customer fields.

    When creating, `name` is required. When updating, only the fields that
    were actually sent are checked and returned.
    """
    errors, clean = {}, {}

    def present(key):
        return creating or key in data

    if present("name"):
        name = _text(data.get("name"))
        if not name:
            errors["name"] = "Customer name is required."
        elif len(name) > 120:
            errors["name"] = "Name is too long (120 characters maximum)."
        else:
            clean["name"] = name

    if present("phone"):
        phone = _text(data.get("phone"))
        if phone is None or (phone and not PHONE_RE.match(phone)):
            errors["phone"] = "Enter a valid phone number, for example +234 801 234 5678."
        else:
            clean["phone"] = phone or None

    if present("email"):
        email = _text(data.get("email"))
        if email is None or (email and (len(email) > 120 or not EMAIL_RE.match(email))):
            errors["email"] = "Enter a valid email address."
        else:
            clean["email"] = email.lower() or None

    if present("request"):
        request_text = _text(data.get("request"))
        if request_text is None or len(request_text) > 200:
            errors["request"] = "Keep this under 200 characters."
        else:
            clean["request"] = request_text or None

    if "last_contacted" in data:
        raw = _text(data.get("last_contacted"))
        if raw:
            parsed = _parse_date(raw)
            if parsed is None:
                errors["last_contacted"] = "Enter a valid date, for example 2026-12-01."
            elif parsed > risk.utcnow():
                errors["last_contacted"] = "The last contact date cannot be in the future."
            else:
                clean["last_contacted"] = parsed

    return clean, errors


def validate_followup(data):
    errors, clean = {}, {}

    follow_up_type = (_text(data.get("follow_up_type")) or "").lower()
    if follow_up_type not in FOLLOW_UP_TYPES:
        errors["follow_up_type"] = "Choose one of: " + ", ".join(FOLLOW_UP_TYPES) + "."
    else:
        clean["follow_up_type"] = follow_up_type

    status = _text(data.get("status")) or "Pending"
    matches = [s for s in FOLLOW_UP_STATUSES if s.lower() == status.lower()]
    if not matches:
        errors["status"] = "Choose one of: " + ", ".join(FOLLOW_UP_STATUSES) + "."
    else:
        clean["status"] = matches[0]

    notes = _text(data.get("notes"))
    if notes is None or len(notes) > 2000:
        errors["notes"] = "Notes must be under 2000 characters."
    else:
        clean["notes"] = notes or None

    ai = data.get("ai_suggested", False)
    clean["ai_suggested"] = ai in (True, 1, "1", "true", "on", "True")

    return clean, errors


def validate_followup_update(data):
    """For PUT /api/followups/:id: only status and notes can change."""
    errors, clean = {}, {}

    if "status" in data:
        status = _text(data.get("status")) or ""
        matches = [s for s in FOLLOW_UP_STATUSES if s.lower() == status.lower()]
        if not matches:
            errors["status"] = "Choose one of: " + ", ".join(FOLLOW_UP_STATUSES) + "."
        else:
            clean["status"] = matches[0]

    if "notes" in data:
        notes = _text(data.get("notes"))
        if notes is None or len(notes) > 2000:
            errors["notes"] = "Notes must be under 2000 characters."
        else:
            clean["notes"] = notes or None

    if not clean and not errors:
        errors["_"] = "Send at least one of: status, notes."

    return clean, errors
