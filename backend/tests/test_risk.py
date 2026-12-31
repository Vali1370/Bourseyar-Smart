import pytest

from app.risk import average_true_range, build_atr_risk_plan


def sample_candles(count=15):
    return [
        {"open": 100.0 + index, "high": 103.0 + index, "low": 98.0 + index, "close": 101.0 + index}
        for index in range(count)
    ]


def test_atr_uses_true_range_including_previous_close_gaps():
    candles = sample_candles()
    candles[-1] = {"open": 120.0, "high": 121.0, "low": 119.0, "close": 120.0}
    # Last true range is 21 because the previous close is 114 and low is 119.
    assert average_true_range(candles, period=14) == pytest.approx((13 * 5.0 + 7.0) / 14)


def test_buy_watch_risk_plan_uses_atr_and_two_to_one_reward_risk():
    plan = build_atr_risk_plan(sample_candles(), "buy_watch")
    assert plan["status"] == "illustrative"
    assert plan["scenario"] == "bullish_scenario"
    assert plan["stop_loss"] < plan["entry_reference"] < plan["target"]
    assert plan["reward_risk_ratio"] == 2.0


def test_sell_watch_risk_plan_is_a_bearish_scenario():
    plan = build_atr_risk_plan(sample_candles(), "sell_watch")
    assert plan["scenario"] == "bearish_scenario"
    assert plan["target"] < plan["entry_reference"] < plan["stop_loss"]


def test_hold_does_not_create_entry_or_exit_levels():
    plan = build_atr_risk_plan([], "hold")
    assert plan["status"] == "not_actionable"
    assert "target" not in plan


def test_atr_rejects_insufficient_or_invalid_candles():
    with pytest.raises(ValueError, match="at least"):
        average_true_range(sample_candles(13), period=14)

    invalid = sample_candles()
    invalid[-1]["high"] = float("nan")
    with pytest.raises(ValueError, match="finite"):
        average_true_range(invalid, period=14)
