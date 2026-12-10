from datetime import datetime, timedelta

import pytest

import risk


@pytest.mark.parametrize("days,expected", [
    (0, "HEALTHY"), (1, "HEALTHY"), (6, "HEALTHY"),
    (7, "MEDIUM"), (10, "MEDIUM"), (13, "MEDIUM"),
    (14, "HIGH"), (28, "HIGH"), (365, "HIGH"),
])
def test_classify_boundaries(days, expected):
    assert risk.classify(days) == expected


def test_classify_uses_custom_thresholds():
    assert risk.classify(5, high_days=5, medium_days=3) == "HIGH"
    assert risk.classify(3, high_days=5, medium_days=3) == "MEDIUM"
    assert risk.classify(2, high_days=5, medium_days=3) == "HEALTHY"


def test_days_since_counts_whole_days():
    now = datetime(2026, 12, 8, 12, 0)
    assert risk.days_since(now - timedelta(days=28, hours=3), now) == 28
    assert risk.days_since(now - timedelta(hours=23), now) == 0


def test_days_since_never_negative():
    now = datetime(2026, 12, 8)
    assert risk.days_since(now + timedelta(days=2), now) == 0


def test_assess_returns_days_and_level():
    now = datetime(2026, 12, 8)
    assert risk.assess(now - timedelta(days=28), now) == (28, "HIGH")
    assert risk.assess(now - timedelta(days=9), now) == (9, "MEDIUM")
    assert risk.assess(now - timedelta(days=2), now) == (2, "HEALTHY")


def test_summarize_counts_levels():
    result = risk.summarize(["HIGH", "HIGH", "MEDIUM", "HEALTHY", "HEALTHY", "HEALTHY"])
    assert result == {"total_customers": 6, "high": 2, "medium": 1, "healthy": 3}


def test_summarize_empty():
    assert risk.summarize([])["total_customers"] == 0
