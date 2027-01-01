from __future__ import annotations

from datetime import datetime, timezone


def assess_data_quality(
    *,
    source: str,
    as_of: datetime,
    received_count: int,
    expected_count: int,
    max_age_seconds: int = 900,
    now: datetime | None = None,
) -> dict[str, object]:
    """Assess provider-reported freshness and universe coverage; does not verify the provider."""
    if not source.strip():
        raise ValueError("source must not be empty")
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of must include a timezone")
    if received_count < 0 or expected_count < 1 or received_count > expected_count:
        raise ValueError("symbol counts must satisfy 0 <= received_count <= expected_count and expected_count > 0")
    if max_age_seconds < 1:
        raise ValueError("max_age_seconds must be positive")

    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("now must include a timezone")
    raw_age_seconds = (current - as_of).total_seconds()
    if raw_age_seconds < -60:
        raise ValueError("as_of must not be more than 60 seconds in the future")
    age_seconds = max(0, int(raw_age_seconds))
    coverage_percent = round(received_count / expected_count * 100, 2)
    fresh = age_seconds <= max_age_seconds
    complete = received_count == expected_count

    return {
        "source": source.strip(),
        "as_of": as_of.isoformat(),
        "age_seconds": age_seconds,
        "max_age_seconds": max_age_seconds,
        "freshness": "fresh" if fresh else "stale",
        "coverage": {
            "received_symbols": received_count,
            "expected_symbols": expected_count,
            "percent": coverage_percent,
            "status": "complete" if complete else "partial",
        },
        "data_status": "provider_reported",
        "provider_verified": False,
        "usable_for_market_scan": fresh and complete,
        "warning": "این ارزیابی فقط فراداده اعلام‌شده توسط منبع را بررسی می‌کند؛ اعتبار منبع و صحت قیمت‌ها مستقلاً تأیید نشده است.",
    }
