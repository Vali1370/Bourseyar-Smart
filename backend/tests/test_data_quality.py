from datetime import datetime, timedelta, timezone

import pytest

from app.data_quality import assess_data_quality


def test_fresh_complete_provider_report_is_eligible_for_scan():
    now = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
    result = assess_data_quality(
        source="sample-provider",
        as_of=now - timedelta(minutes=5),
        received_count=100,
        expected_count=100,
        max_age_seconds=900,
        now=now,
    )
    assert result["freshness"] == "fresh"
    assert result["coverage"]["status"] == "complete"
    assert result["usable_for_market_scan"] is True
    assert result["provider_verified"] is False


def test_stale_or_partial_data_is_not_eligible_for_scan():
    now = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
    stale = assess_data_quality(
        source="sample-provider",
        as_of=now - timedelta(hours=1),
        received_count=100,
        expected_count=100,
        now=now,
    )
    partial = assess_data_quality(
        source="sample-provider",
        as_of=now,
        received_count=80,
        expected_count=100,
        now=now,
    )
    assert stale["usable_for_market_scan"] is False
    assert partial["usable_for_market_scan"] is False


@pytest.mark.parametrize(
    "kwargs",
    [
        {"source": " ", "as_of": datetime.now(timezone.utc), "received_count": 1, "expected_count": 1},
        {"source": "x", "as_of": datetime(2026, 1, 1), "received_count": 1, "expected_count": 1},
        {"source": "x", "as_of": datetime.now(timezone.utc), "received_count": 2, "expected_count": 1},
    ],
)
def test_invalid_metadata_is_rejected(kwargs):
    with pytest.raises(ValueError):
        assess_data_quality(**kwargs)
