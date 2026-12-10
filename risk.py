"""
The risk engine: the heart of SmartOps.

It answers one question per customer: "how long has it been since you were
last in touch?" and turns the answer into a risk level.

    HIGH     14+ days quiet   -> urgent, follow up now
    MEDIUM    7-13 days quiet -> follow-up recommended
    HEALTHY   under 7 days    -> nothing to do

This file has no database or web code in it on purpose. It is plain
Python that takes dates in and gives levels out, so it is easy to test
and easy to change later (for example, per-business thresholds).
"""
from datetime import datetime, timezone

HIGH = "HIGH"
MEDIUM = "MEDIUM"
HEALTHY = "HEALTHY"

DEFAULT_HIGH_DAYS = 14
DEFAULT_MEDIUM_DAYS = 7


def utcnow():
    """Current UTC time as a naive datetime (what SQLite stores)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def days_since(last_contacted, now=None):
    """Whole days between the last contact and now. Never negative."""
    now = now or utcnow()
    return max((now - last_contacted).days, 0)


def classify(days, high_days=DEFAULT_HIGH_DAYS, medium_days=DEFAULT_MEDIUM_DAYS):
    """Turn a number of quiet days into HIGH / MEDIUM / HEALTHY."""
    if days >= high_days:
        return HIGH
    if days >= medium_days:
        return MEDIUM
    return HEALTHY


def assess(last_contacted, now=None,
           high_days=DEFAULT_HIGH_DAYS, medium_days=DEFAULT_MEDIUM_DAYS):
    """Return (days_inactive, risk_level) for one customer."""
    days = days_since(last_contacted, now)
    return days, classify(days, high_days, medium_days)


def summarize(levels):
    """Count how many customers are at each level.

    `levels` is any iterable of HIGH / MEDIUM / HEALTHY strings.
    """
    counts = {HIGH: 0, MEDIUM: 0, HEALTHY: 0}
    total = 0
    for level in levels:
        counts[level] += 1
        total += 1
    return {
        "total_customers": total,
        "high": counts[HIGH],
        "medium": counts[MEDIUM],
        "healthy": counts[HEALTHY],
    }
