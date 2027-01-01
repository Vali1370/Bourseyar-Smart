from datetime import datetime, timedelta, timezone

import pytest

from app.backtest import run_backtest, run_walk_forward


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



def test_walk_forward_selects_on_train_and_evaluates_next_holdout(monkeypatch):
    from app import backtest

    data = candles_from_closes([100 + (index % 11) for index in range(210)])
    calls = []

    def fake_run(rows, *, strategy="ema_rsi", **kwargs):
        calls.append((rows[0]["timestamp"], rows[-1]["timestamp"], strategy, len(rows)))
        training = len(calls) <= 3
        returns = {"ema_rsi": 2.0, "macd": 5.0, "rsi_reversal": 3.0}
        value = returns[strategy] if training else 1.0
        capital = kwargs["initial_capital"]
        final = capital * (1 + value / 100)
        return {
            "strategy_id": strategy,
            "metrics": {
                "trade_count": 1,
                "total_return_percent": value,
                "max_drawdown_percent": 1.0,
            },
            "trades": [{"net_pnl": final - capital}],
            "equity_curve": [
                {"timestamp": rows[0]["timestamp"].isoformat(), "equity": capital},
                {"timestamp": rows[-1]["timestamp"].isoformat(), "equity": final},
            ],
        }

    monkeypatch.setattr(backtest, "run_backtest", fake_run)
    result = backtest.run_walk_forward(
        data,
        train_bars=120,
        test_bars=90,
        strategies=("ema_rsi", "macd", "rsi_reversal"),
    )
    assert result["evaluated_fold_count"] == 1
    assert result["folds"][0]["selected_strategy"] == "macd"
    assert result["folds"][0]["training_end"] < result["folds"][0]["test_start"]
    assert calls[-1][2] == "macd"
    assert calls[-1][3] == 90
    assert result["provider_verified"] is False
    assert result["metrics"]["positive_fold_count"] == 1
    assert result["metrics"]["positive_fold_rate_percent"] == 100.0
    assert result["metrics"]["average_fold_return_percent"] == 1.0
    assert result["metrics"]["best_fold_return_percent"] == 1.0
    assert result["metrics"]["worst_fold_return_percent"] == 1.0
    assert result["metrics"]["strategy_selection_counts"] == {"macd": 1}


def test_walk_forward_rejects_overlapping_or_short_windows():
    data = candles_from_closes([100 + (index % 5) for index in range(240)])
    with pytest.raises(ValueError, match="step_bars must be"):
        run_walk_forward(data, train_bars=120, test_bars=90, step_bars=60)
    with pytest.raises(ValueError, match="train_bars and test_bars"):
        run_walk_forward(data, train_bars=50, test_bars=90)


def test_training_regime_classifier_distinguishes_trend_and_flat_series():
    from app.backtest import _classify_training_regime

    assert _classify_training_regime(candles_from_closes([100 + i * 2 for i in range(120)])) == "bullish"
    assert _classify_training_regime(candles_from_closes([340 - i * 2 for i in range(120)])) == "bearish"
    assert _classify_training_regime(candles_from_closes([100 + (i % 2) * 0.01 for i in range(120)])) == "sideways"


def test_walk_forward_regime_is_based_only_on_training_window(monkeypatch):
    from app import backtest

    data = candles_from_closes([100 + i * 0.8 for i in range(120)] + [196 - i * 0.8 for i in range(90)])
    def fake_run(rows, *, strategy="ema_rsi", **kwargs):
        capital = kwargs["initial_capital"]
        final = capital * 1.01
        return {
            "strategy_id": strategy,
            "metrics": {"trade_count": 1, "total_return_percent": 1.0, "max_drawdown_percent": 1.0},
            "trades": [{"net_pnl": final - capital}],
            "equity_curve": [
                {"timestamp": rows[0]["timestamp"].isoformat(), "equity": capital},
                {"timestamp": rows[-1]["timestamp"].isoformat(), "equity": final},
            ],
        }
    monkeypatch.setattr(backtest, "run_backtest", fake_run)
    result = backtest.run_walk_forward(data, train_bars=120, test_bars=90, strategies=("macd",))
    fold = result["folds"][0]
    assert fold["training_regime"] == "bullish"
    assert fold["test_start"] > fold["training_end"]
    assert result["metrics"]["training_regime_performance"]["bullish"]["fold_count"] == 1
    assert result["metrics"]["training_regime_performance"]["bearish"]["fold_count"] == 0



def test_training_regime_classifier_uses_ema_distance():
    from app.backtest import _classify_training_regime

    rising = candles_from_closes([100 * (1.004 ** index) for index in range(120)])
    falling = candles_from_closes([100 * (0.996 ** index) for index in range(120)])
    flat = candles_from_closes([100.0] * 120)
    assert _classify_training_regime(rising) == "bullish"
    assert _classify_training_regime(falling) == "bearish"
    assert _classify_training_regime(flat) == "sideways"


def test_walk_forward_regime_metrics_are_grouped_by_training_window_only(monkeypatch):
    from app import backtest

    data = candles_from_closes([100 + (index % 8) for index in range(300)])
    regimes = iter(["bullish", "bearish", "sideways"])
    monkeypatch.setattr(backtest, "_classify_training_regime", lambda rows: next(regimes))

    def fake_run(rows, *, strategy="ema_rsi", **kwargs):
        capital = kwargs["initial_capital"]
        training = len(rows) == 120
        result_return = {"ema_rsi": 2.0, "macd": 1.0, "rsi_reversal": 0.5}[strategy] if training else 1.0
        if not training:
            result_return = 3.0 if rows[0]["timestamp"].day == 1 else (-2.0 if rows[0]["timestamp"].day == 1 else 1.0)
        final = capital * (1 + result_return / 100)
        return {
            "strategy_id": strategy,
            "metrics": {"trade_count": 1, "total_return_percent": result_return, "max_drawdown_percent": 1.0},
            "trades": [{"net_pnl": final - capital}],
            "equity_curve": [
                {"timestamp": rows[0]["timestamp"].isoformat(), "equity": capital},
                {"timestamp": rows[-1]["timestamp"].isoformat(), "equity": final},
            ],
        }

    monkeypatch.setattr(backtest, "run_backtest", fake_run)
    result = backtest.run_walk_forward(data, train_bars=120, test_bars=60, step_bars=60)
    assert [fold["training_regime"] for fold in result["folds"]] == ["bullish", "bearish", "sideways"]
    assert set(result["metrics"]["training_regime_performance"]) == {"bullish", "bearish", "sideways"}
    assert all(item["fold_count"] == 1 for item in result["metrics"]["training_regime_performance"].values())
    assert result["regime_method"].startswith("EMA20 versus EMA50")


def test_cost_sensitivity_reuses_same_strategy_and_marks_liquidity_unmodelled():
    from app.backtest import run_cost_sensitivity

    candles = candles_from_closes([100 + (i % 7) for i in range(70)] + [107 + i * 1.2 for i in range(25)])
    scenarios = [
        {"id": "base", "label": "Base", "fee_bps": 0.5, "slippage_bps": 5},
        {"id": "stress", "label": "Stress", "fee_bps": 25, "slippage_bps": 50},
    ]
    first = run_cost_sensitivity(candles, scenarios=scenarios, strategy="macd")
    second = run_cost_sensitivity(candles, scenarios=scenarios, strategy="macd")
    assert first == second
    assert first["strategy_id"] == "macd"
    assert first["provider_verified"] is False
    assert first["scenario_count"] == 2
    assert [item["id"] for item in first["scenarios"]] == ["base", "stress"]
    assert first["scenarios"][0]["fee_bps_per_side"] == 0.5
    assert first["scenarios"][1]["slippage_bps_per_side"] == 50
    assert first["liquidity_impact"]["status"] == "not_modelled"
    assert "illustrative" in first["assumption_note"]


def test_cost_sensitivity_rejects_duplicate_or_invalid_scenarios():
    from app.backtest import run_cost_sensitivity

    candles = candles_from_closes([100 + (i % 5) for i in range(70)])
    duplicate = [
        {"id": "same", "fee_bps": 1, "slippage_bps": 2},
        {"id": "same", "fee_bps": 3, "slippage_bps": 4},
    ]
    with pytest.raises(ValueError, match="unique"):
        run_cost_sensitivity(candles, scenarios=duplicate)
    invalid = [{"id": "bad", "fee_bps": 501, "slippage_bps": 2}]
    with pytest.raises(ValueError, match="outside supported limits"):
        run_cost_sensitivity(candles, scenarios=invalid)




def test_cost_sensitivity_reports_deltas_against_named_base_scenario():
    from app.backtest import run_cost_sensitivity

    candles = candles_from_closes([100 + (i % 7) for i in range(70)] + [107 + i * 1.2 for i in range(25)])
    result = run_cost_sensitivity(
        candles,
        strategy="macd",
        scenarios=[
            {"id": "stress", "label": "Stress", "fee_bps": 25, "slippage_bps": 50},
            {"id": "base", "label": "Base", "fee_bps": 0.5, "slippage_bps": 5},
        ],
    )
    assert result["base_scenario_id"] == "base"
    by_id = {item["id"]: item for item in result["scenarios"]}
    base = by_id["base"]
    stress = by_id["stress"]
    assert base["comparison_to_base"]["net_profit_delta"] == 0
    assert base["comparison_to_base"]["return_delta_percentage_points"] == 0
    assert stress["comparison_to_base"]["reference_scenario_id"] == "base"
    assert stress["comparison_to_base"]["net_profit_delta"] == round(
        stress["metrics"]["net_profit"] - base["metrics"]["net_profit"], 4
    )
    assert stress["comparison_to_base"]["return_delta_percentage_points"] == round(
        stress["metrics"]["total_return_percent"] - base["metrics"]["total_return_percent"], 4
    )
