from datetime import datetime, timedelta, timezone

import pytest

from app.backtest import run_backtest


def candles_from_closes(closes):
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    return [
        {
            "timestamp": start + timedelta(days=i),
            "open": value,
            "high": value * 1.01,
            "low": value * 0.99,
            "close": value,
            "volume": 1000,
        }
        for i, value in enumerate(closes)
    ]


def test_backtest_returns_metrics_and_never_claims_provider_verification():
    # Deterministic oscillating-to-rising series exercises the API contract without
    # asserting that a particular market strategy is profitable.
    closes = [100 + (i % 7) for i in range(70)] + [107 + i * 1.2 for i in range(20)]
    result = run_backtest(candles_from_closes(closes), fee_bps=2, slippage_bps=3)
    assert result["data_status"] == "user_supplied_historical"
    assert result["provider_verified"] is False
    assert "metrics" in result and "equity_curve" in result
    assert result["assumptions"]["entry"].startswith("next candle open")
    assert result["metrics"]["initial_capital"] == 100_000_000


def test_backtest_rejects_naive_or_unordered_timestamps():
    data = candles_from_closes([100 + i for i in range(65)])
    data[4]["timestamp"] = datetime(2025, 1, 5)
    with pytest.raises(ValueError, match="timezone-aware"):
        run_backtest(data)

    data = candles_from_closes([100 + i for i in range(65)])
    data[5]["timestamp"] = data[4]["timestamp"]
    with pytest.raises(ValueError, match="strictly increasing"):
        run_backtest(data)


def test_backtest_rejects_bad_ohlc_and_too_few_bars():
    with pytest.raises(ValueError, match="at least 60"):
        run_backtest(candles_from_closes([100] * 59))
    data = candles_from_closes([100 + i for i in range(65)])
    data[-1]["high"] = 1
    with pytest.raises(ValueError, match="inconsistent"):
        run_backtest(data)


@pytest.mark.parametrize("strategy", ["ema_rsi", "macd", "rsi_reversal"])
def test_backtest_supports_each_comparison_strategy(strategy):
    closes = [100 + (i % 9) for i in range(75)] + [108 + i * 0.8 for i in range(25)]
    result = run_backtest(candles_from_closes(closes), strategy=strategy)
    assert result["strategy_id"] == strategy
    assert result["data_status"] == "user_supplied_historical"
    assert result["provider_verified"] is False
    assert result["metrics"]["trade_count"] >= 0


def test_backtest_rejects_unknown_strategy():
    with pytest.raises(ValueError, match="strategy must be"):
        run_backtest(candles_from_closes([100 + (i % 4) for i in range(70)]), strategy="magic")
