import pytest

from app.structure import analyze_breakout, analyze_multi_timeframe


def candle(o, h, low, c, volume=100):
    return {"open": o, "high": h, "low": low, "close": c, "volume": volume}


def test_multi_timeframe_reports_bullish_consensus():
    rising = [100 + i for i in range(60)]
    result = analyze_multi_timeframe({"daily": rising, "weekly": rising, "monthly": rising})
    assert result["consensus"] == "bullish"
    assert result["agreement_count"] == 3
    assert result["data_status"] == "demo"


def test_multi_timeframe_rejects_unknown_period():
    with pytest.raises(ValueError):
        analyze_multi_timeframe({"hourly": [100 + i for i in range(60)]})


def test_detects_close_breakout():
    candles = [candle(100, 105, 95, 101) for _ in range(20)]
    candles.append(candle(104, 110, 103, 108, 300))
    result = analyze_breakout(candles, lookback=20)
    assert result["state"] == "bullish_close_breakout"
    assert result["volume_confirmation"] is True


def test_detects_possible_false_breakout():
    candles = [candle(100, 105, 95, 101) for _ in range(20)]
    candles.append(candle(104, 108, 100, 103))
    assert analyze_breakout(candles, lookback=20)["state"] == "possible_bullish_false_breakout"


def test_breakout_requires_history():
    with pytest.raises(ValueError):
        analyze_breakout([candle(10, 11, 9, 10)] * 5, lookback=5)
