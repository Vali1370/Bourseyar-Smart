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



def test_scanner_ranks_buy_watch_before_sell_watch_and_assigns_stable_ranks():
    now = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
    result = scan_market_snapshot(
        snapshot={
            "BULL": {"source": "fixture", "as_of": now, "closes": [100 + i for i in range(60)]},
            "BEAR": {"source": "fixture", "as_of": now, "closes": [200 - i for i in range(60)]},
        },
        expected_symbols=["BEAR", "BULL"],
        now=now,
    )

    candidates = result["candidates"]
    assert [item["symbol"] for item in candidates] == ["BULL", "BEAR"]
    assert [item["analysis"]["action"] for item in candidates] == ["buy_watch", "sell_watch"]
    assert [item["rank"] for item in candidates] == [1, 2]



def test_scanner_attaches_atr_risk_plan_when_ohlc_is_available():
    now = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
    closes = [100 + index for index in range(60)]
    candles = [
        {"open": close - 0.5, "high": close + 1.0, "low": close - 1.0, "close": close}
        for close in closes
    ]
    result = scan_market_snapshot(
        snapshot={
            "BULL": {
                "source": "fixture",
                "as_of": now,
                "closes": closes,
                "candles": candles,
            }
        },
        expected_symbols=["BULL"],
        now=now,
    )
    candidate = result["candidates"][0]
    assert candidate["analysis"]["action"] == "buy_watch"
    assert candidate["risk_plan"]["status"] == "illustrative"
    assert candidate["risk_plan"]["method"] == "ATR(14)"
    assert candidate["risk_plan"]["stop_loss"] < candidate["risk_plan"]["entry_reference"]
    assert candidate["risk_plan"]["target"] > candidate["risk_plan"]["entry_reference"]
