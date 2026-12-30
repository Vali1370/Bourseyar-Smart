import pytest

from app.technical import build_signal, support_resistance, trend_analysis


def test_support_resistance_returns_levels_on_both_sides_when_present():
    prices = [100 + (i % 5) for i in range(40)]
    result = support_resistance(prices)
    assert set(result) == {"support", "resistance"}
    assert all(level <= prices[-1] for level in result["support"])
    assert all(level >= prices[-1] for level in result["resistance"])


def test_trend_analysis_has_known_direction():
    rising = [100 + i for i in range(60)]
    assert trend_analysis(rising)["direction"] == "bullish"
    falling = [200 - i for i in range(60)]
    assert trend_analysis(falling)["direction"] == "bearish"


def test_signal_is_always_marked_demo():
    result = build_signal([100 + i * 0.5 for i in range(60)])
    assert result["data_status"] == "demo"
    assert result["action"] in {"buy_watch", "sell_watch", "hold"}
    assert "warning" in result
    assert 0 <= result["confidence"] <= 85


def test_invalid_prices_are_rejected():
    with pytest.raises(ValueError):
        build_signal([100.0] * 29)
    with pytest.raises(ValueError):
        trend_analysis([100.0] * 29)


def test_invalid_price_values_are_rejected():
    with pytest.raises(ValueError):
        build_signal([100.0] * 29 + [float("nan")])
