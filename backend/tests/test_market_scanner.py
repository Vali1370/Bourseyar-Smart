from datetime import datetime, timedelta, timezone

from app.market_scanner import scan_market_snapshot


def test_scanner_analyzes_valid_symbols_and_sorts_by_score_strength():
    now = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
    rising = [100 + i for i in range(60)]
    sideways = [100 + (i % 3) for i in range(60)]
    result = scan_market_snapshot(
        snapshot={
            "AAA": {"source": "fixture", "as_of": now, "closes": rising},
            "BBB": {"source": "fixture", "as_of": now, "closes": sideways},
        },
        expected_symbols=["aaa", "bbb"],
        now=now,
    )
    assert result["data_status"] == "demo"
    assert result["provider_verified"] is False
    assert result["scanned_symbols"] == 2
    scores = [abs(item["analysis"]["score"]) for item in result["candidates"]]
    assert scores == sorted(scores, reverse=True)


def test_scanner_rejects_missing_stale_and_invalid_symbols():
    now = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
    result = scan_market_snapshot(
        snapshot={
            "OLD": {
                "source": "fixture",
                "as_of": now - timedelta(hours=1),
                "closes": [100 + i for i in range(60)],
            },
            "BAD": {
                "source": "fixture",
                "as_of": now,
                "closes": [100.0] * 59 + [float("nan")],
            },
        },
        expected_symbols=["MISSING", "OLD", "BAD"],
        now=now,
    )
    assert result["scanned_symbols"] == 0
    assert result["rejected_symbols"] == 3
    assert {item["reason"] for item in result["rejected"]} == {
        "missing_data",
        "stale_data",
        "invalid_prices",
    }


def test_scanner_rejects_duplicate_universe_and_bad_time():
    now = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
    try:
        scan_market_snapshot(snapshot={}, expected_symbols=["AAA", "aaa"], now=now)
        assert False, "duplicate symbols should fail"
    except ValueError as exc:
        assert "unique" in str(exc)

    try:
        scan_market_snapshot(snapshot={}, expected_symbols=["AAA"], now=datetime(2026, 1, 1))
        assert False, "naive datetime should fail"
    except ValueError as exc:
        assert "timezone" in str(exc)
