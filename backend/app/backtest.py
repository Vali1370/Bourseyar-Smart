from __future__ import annotations

from datetime import datetime
from math import isfinite
from typing import Mapping, Sequence

from app.indicators import ema, rsi, macd


def _validate_candles(candles: Sequence[Mapping[str, object]]) -> list[dict[str, object]]:
    if len(candles) < 60:
        raise ValueError("at least 60 chronological candles are required")
    parsed: list[dict[str, object]] = []
    previous: datetime | None = None
    for raw in candles:
        stamp = raw.get("timestamp")
        if not isinstance(stamp, datetime) or stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError("every candle timestamp must be timezone-aware")
        if previous is not None and stamp <= previous:
            raise ValueError("candle timestamps must be strictly increasing")
        previous = stamp
        row: dict[str, object] = {"timestamp": stamp}
        try:
            for key in ("open", "high", "low", "close"):
                value = float(raw[key])
                if not isfinite(value) or value <= 0:
                    raise ValueError("OHLC values must be finite and positive")
                row[key] = value
            volume = float(raw.get("volume", 0))
            if not isfinite(volume) or volume < 0:
                raise ValueError("volume must be finite and non-negative")
            row["volume"] = volume
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("each candle must contain valid OHLCV values") from exc
        if row["high"] < max(row["open"], row["close"], row["low"]) or row["low"] > min(row["open"], row["close"], row["high"]):
            raise ValueError("inconsistent OHLC candle")
        parsed.append(row)
    return parsed


def _equity_metrics(equity: list[dict[str, object]]) -> float:
    peak = 0.0
    max_drawdown = 0.0
    for point in equity:
        value = float(point["equity"])
        peak = max(peak, value)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - value) / peak)
    return round(max_drawdown * 100, 4)


def _classify_training_regime(candles: Sequence[Mapping[str, object]], *, slope_threshold: float = 0.0005) -> str:
    """Classify the training window only; positive/negative normalized OLS slope."""
    closes = [float(row["close"]) for row in candles[-60:]]
    if len(closes) < 30:
        raise ValueError("at least 30 training closes are required for regime classification")
    x_mean = (len(closes) - 1) / 2
    y_mean = sum(closes) / len(closes)
    denominator = sum((index - x_mean) ** 2 for index in range(len(closes)))
    slope = sum((index - x_mean) * (value - y_mean) for index, value in enumerate(closes)) / denominator
    normalized_slope = slope / y_mean if y_mean else 0.0
    if normalized_slope > slope_threshold:
        return "bullish"
    if normalized_slope < -slope_threshold:
        return "bearish"
    return "sideways"


def _classify_training_regime(candles: Sequence[Mapping[str, object]], threshold_percent: float = 2.0) -> str:
    """Heuristic regime label using training-window data only (EMA20 vs EMA50)."""
    closes = [float(item["close"]) for item in candles]
    fast = ema(closes, 20)
    slow = ema(closes, 50)
    fast_value, slow_value = fast[-1], slow[-1]
    if fast_value is None or slow_value is None or slow_value <= 0:
        return "sideways"
    distance_percent = (float(fast_value) / float(slow_value) - 1.0) * 100
    if distance_percent >= threshold_percent:
        return "bullish"
    if distance_percent <= -threshold_percent:
        return "bearish"
    return "sideways"


def run_backtest(
    candles: Sequence[Mapping[str, object]],
    *,
    initial_capital: float = 100_000_000,
    risk_per_trade: float = 0.01,
    max_position_fraction: float = 0.95,
    fee_bps: float = 0.5,
    slippage_bps: float = 5.0,
    atr_period: int = 14,
    stop_atr_multiple: float = 1.5,
    reward_risk_multiple: float = 2.0,
    strategy: str = "ema_rsi",
) -> dict[str, object]:
    """Long-only historical simulation; signals execute at the next candle open."""
    data = _validate_candles(candles)
    numeric_params = (initial_capital, risk_per_trade, max_position_fraction, fee_bps, slippage_bps, stop_atr_multiple, reward_risk_multiple)
    if any(not isfinite(float(x)) for x in numeric_params):
        raise ValueError("backtest parameters must be finite")
    if initial_capital <= 0 or not 0 < risk_per_trade <= 0.05:
        raise ValueError("initial_capital must be positive and risk_per_trade must be in (0, 0.05]")
    if not 0 < max_position_fraction <= 1 or fee_bps < 0 or slippage_bps < 0:
        raise ValueError("invalid position, fee, or slippage parameter")
    if stop_atr_multiple <= 0 or reward_risk_multiple <= 0 or atr_period < 2:
        raise ValueError("ATR and reward/risk parameters must be positive")

    if strategy not in {"ema_rsi", "macd", "rsi_reversal"}:
        raise ValueError("strategy must be ema_rsi, macd, or rsi_reversal")
    closes = [float(x["close"]) for x in data]
    fast = ema(closes, 12)
    slow = ema(closes, 26)
    rsi_values = rsi(closes, 14)
    macd_values = macd(closes, 12, 26, 9) if strategy == "macd" else None
    # Rolling SMA-based ATR; each value uses only bars up to its own index.
    true_ranges: list[float] = []
    for i, bar in enumerate(data):
        high, low = float(bar["high"]), float(bar["low"])
        previous_close = float(data[i - 1]["close"]) if i else None
        true_ranges.append(high - low if previous_close is None else max(
            high - low, abs(high - previous_close), abs(low - previous_close)
        ))
    atr_values: list[float | None] = [None] * len(data)
    for i in range(atr_period - 1, len(data)):
        atr_values[i] = sum(true_ranges[i - atr_period + 1:i + 1]) / atr_period

    cash = float(initial_capital)
    quantity = 0.0
    entry_price = stop_price = target_price = 0.0
    entry_time: datetime | None = None
    entry_fee = 0.0
    pending_bearish_exit = False
    trades: list[dict[str, object]] = []
    equity_curve: list[dict[str, object]] = []
    slip = slippage_bps / 10_000
    fee = fee_bps / 10_000

    def close_position(index: int, raw_price: float, reason: str) -> None:
        nonlocal cash, quantity, entry_price, stop_price, target_price, entry_time, entry_fee, pending_bearish_exit
        fill = raw_price * (1 - slip)
        gross = (fill - entry_price) * quantity
        exit_fee = fill * quantity * fee
        cash += fill * quantity - exit_fee
        net = gross - entry_fee - exit_fee
        trades.append({
            "entry_time": entry_time.isoformat() if entry_time else None,
            "exit_time": data[index]["timestamp"].isoformat(),
            "entry_price": round(entry_price, 4),
            "exit_price": round(fill, 4),
            "quantity": round(quantity, 8),
            "net_pnl": round(net, 4),
            "return_percent": round(net / (entry_price * quantity) * 100, 4) if quantity else 0,
            "exit_reason": reason,
        })
        quantity = 0.0
        entry_price = stop_price = target_price = 0.0
        entry_time = None
        entry_fee = 0.0
        pending_bearish_exit = False

    for i, bar in enumerate(data):
        # Orders triggered by the previous close execute at this bar's open.
        if quantity > 0 and pending_bearish_exit:
            close_position(i, float(bar["open"]), "ema_bearish")
            pending_bearish_exit = False

        # First manage any position carried into this candle.
        if quantity > 0:
            op, hi, lo = float(bar["open"]), float(bar["high"]), float(bar["low"])
            if op <= stop_price:
                close_position(i, op, "stop_gap")
            elif op >= target_price:
                close_position(i, target_price, "target_gap")
            elif lo <= stop_price:
                # If both barriers are touched, assume the stop was hit first.
                close_position(i, stop_price, "stop")
            elif hi >= target_price:
                close_position(i, target_price, "target")

        # A signal from candle i-1 may enter only at candle i's open.
        signal_index = i - 1
        if quantity == 0 and signal_index >= 1:
            rsi_now = rsi_values[signal_index]
            atr = atr_values[signal_index]
            if strategy == "ema_rsi":
                crossed_up = (
                    fast[signal_index - 1] is not None
                    and slow[signal_index - 1] is not None
                    and fast[signal_index] is not None
                    and slow[signal_index] is not None
                    and fast[signal_index - 1] <= slow[signal_index - 1]
                    and fast[signal_index] > slow[signal_index]
                )
                entry_signal = crossed_up and rsi_now is not None and 50 <= rsi_now <= 68
            elif strategy == "macd":
                line, signal_line = macd_values["macd"], macd_values["signal"]
                entry_signal = (
                    line[signal_index - 1] is not None and signal_line[signal_index - 1] is not None
                    and line[signal_index] is not None and signal_line[signal_index] is not None
                    and line[signal_index - 1] <= signal_line[signal_index - 1]
                    and line[signal_index] > signal_line[signal_index]
                )
            else:
                entry_signal = (
                    rsi_values[signal_index - 1] is not None and rsi_now is not None
                    and rsi_values[signal_index - 1] <= 30 < rsi_now
                )
            if entry_signal and atr is not None:
                fill = float(bar["open"]) * (1 + slip)
                stop = fill - float(atr) * stop_atr_multiple
                target = fill + float(atr) * stop_atr_multiple * reward_risk_multiple
                risk_budget = cash * risk_per_trade
                by_risk = risk_budget / (fill - stop)
                by_capital = cash * max_position_fraction / (fill * (1 + fee))
                qty = max(0.0, min(by_risk, by_capital))
                if qty > 0 and stop > 0:
                    entry_cost = fill * qty
                    entry_fee = entry_cost * fee
                    cash -= entry_cost + entry_fee
                    quantity = qty
                    entry_price, stop_price, target_price = fill, stop, target
                    entry_time = bar["timestamp"]

                    # The entry candle's remaining range is tradable after its open.
                    hi, lo = float(bar["high"]), float(bar["low"])
                    if lo <= stop_price:
                        close_position(i, stop_price, "stop")
                    elif hi >= target_price:
                        close_position(i, target_price, "target")

        # Strategy-specific close signal is queued for the following candle's open.
        if quantity > 0:
            if strategy == "ema_rsi":
                exit_signal = fast[i] is not None and slow[i] is not None and fast[i] < slow[i]
            elif strategy == "macd":
                exit_signal = macd_values["macd"][i] is not None and macd_values["signal"][i] is not None and macd_values["macd"][i] < macd_values["signal"][i]
            else:
                exit_signal = rsi_values[i] is not None and rsi_values[i] >= 65
            if exit_signal:
                pending_bearish_exit = True

        mark = cash + quantity * float(bar["close"])
        equity_curve.append({"timestamp": bar["timestamp"].isoformat(), "equity": round(mark, 4)})

    if quantity > 0:
        close_position(len(data) - 1, float(data[-1]["close"]), "end_of_data")
        equity_curve[-1]["equity"] = round(cash, 4)

    pnls = [float(t["net_pnl"]) for t in trades]
    wins = [x for x in pnls if x > 0]
    losses = [x for x in pnls if x < 0]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    final_equity = cash
    total_return = (final_equity / initial_capital - 1) * 100
    return {
        "strategy": {
            "ema_rsi": "EMA12/EMA26 bullish crossover + RSI14 50-68; exit below EMA crossover",
            "macd": "MACD(12,26,9) bullish crossover; exit on bearish crossover",
            "rsi_reversal": "RSI14 crosses back above 30; exit when RSI14 reaches 65",
        }[strategy] + "; long-only",
        "strategy_id": strategy,
        "data_status": "user_supplied_historical",
        "provider_verified": False,
        "assumptions": {
            "entry": "next candle open after confirmed signal",
            "stop_target_same_candle": "stop first (conservative)",
            "gap_handling": "stop gaps fill at open; target gaps fill at target",
            "fee_bps_per_side": fee_bps,
            "slippage_bps_per_side": slippage_bps,
            "risk_per_trade": risk_per_trade,
            "max_position_fraction": max_position_fraction,
            "atr": f"SMA-based ATR({atr_period})",
            "short_selling": False,
        },
        "metrics": {
            "initial_capital": round(initial_capital, 4),
            "final_equity": round(final_equity, 4),
            "net_profit": round(final_equity - initial_capital, 4),
            "total_return_percent": round(total_return, 4),
            "trade_count": len(trades),
            "win_rate_percent": round(len(wins) / len(trades) * 100, 4) if trades else 0,
            "profit_factor": round(gross_profit / gross_loss, 4) if gross_loss else (None if not gross_profit else "infinite"),
            "average_trade_pnl": round(sum(pnls) / len(pnls), 4) if trades else 0,
            "max_drawdown_percent": _equity_metrics(equity_curve),
        },
        "trades": trades,
        "equity_curve": equity_curve,
        "warning": "بک‌تست روی داده ورودی است؛ کیفیت/کامل‌بودن داده، محدودیت دامنه نوسان، صف، توقف نماد و بازماندگی نمادها مستقل تأیید نشده است. نتایج گذشته تضمین‌کننده آینده نیست.",
    }



def run_walk_forward(
    candles: Sequence[Mapping[str, object]],
    *,
    train_bars: int = 120,
    test_bars: int = 90,
    step_bars: int | None = None,
    initial_capital: float = 100_000_000,
    risk_per_trade: float = 0.01,
    max_position_fraction: float = 0.95,
    fee_bps: float = 0.5,
    slippage_bps: float = 5.0,
    atr_period: int = 14,
    stop_atr_multiple: float = 1.5,
    reward_risk_multiple: float = 2.0,
    strategies: Sequence[str] = ("ema_rsi", "macd", "rsi_reversal"),
) -> dict[str, object]:
    """Select on each training window, then evaluate only on the following holdout."""
    data = _validate_candles(candles)
    step = test_bars if step_bars is None else step_bars
    if train_bars < 60 or test_bars < 60 or step < test_bars:
        raise ValueError("train_bars and test_bars must be >= 60; step_bars must be >= test_bars")
    allowed = {"ema_rsi", "macd", "rsi_reversal"}
    selected_strategies = tuple(dict.fromkeys(strategies))
    if not selected_strategies or any(item not in allowed for item in selected_strategies):
        raise ValueError("strategies must contain one or more supported strategy ids")
    if len(data) < train_bars + test_bars:
        raise ValueError("not enough candles for one training and out-of-sample window")

    common = {
        "initial_capital": initial_capital,
        "risk_per_trade": risk_per_trade,
        "max_position_fraction": max_position_fraction,
        "fee_bps": fee_bps,
        "slippage_bps": slippage_bps,
        "atr_period": atr_period,
        "stop_atr_multiple": stop_atr_multiple,
        "reward_risk_multiple": reward_risk_multiple,
    }
    folds: list[dict[str, object]] = []
    stitched_equity: list[dict[str, object]] = []
    aggregate_trades: list[dict[str, object]] = []
    compounded_capital = float(initial_capital)
    cursor = 0

    while cursor + train_bars + test_bars <= len(data):
        train = data[cursor:cursor + train_bars]
        test_start = cursor + train_bars
        test = data[test_start:test_start + test_bars]
        training_regime = _classify_training_regime(train)
        training_results = [
            run_backtest(train, strategy=strategy, **common)
            for strategy in selected_strategies
        ]
        eligible = [item for item in training_results if item["metrics"]["trade_count"] > 0]
        if not eligible:
            folds.append({
                "fold": len(folds) + 1,
                "training_start": train[0]["timestamp"].isoformat(),
                "training_end": train[-1]["timestamp"].isoformat(),
                "test_start": test[0]["timestamp"].isoformat(),
                "test_end": test[-1]["timestamp"].isoformat(),
                "training_regime": training_regime,
                "selected_strategy": None,
                "status": "no_training_trades",
            })
            cursor += step
            continue

        winner = max(
            eligible,
            key=lambda item: (
                item["metrics"]["total_return_percent"],
                -item["metrics"]["max_drawdown_percent"],
                item["metrics"]["trade_count"],
            ),
        )
        test_result = run_backtest(test, strategy=winner["strategy_id"], **common)
        fold_start_capital = compounded_capital
        fold_final = fold_start_capital * (
            1 + float(test_result["metrics"]["total_return_percent"]) / 100
        )
        for point in test_result["equity_curve"]:
            stitched_equity.append({
                "timestamp": point["timestamp"],
                "equity": round(
                    fold_start_capital * float(point["equity"]) / initial_capital, 4
                ),
                "fold": len(folds) + 1,
            })
        for trade in test_result["trades"]:
            copied = dict(trade)
            copied["fold"] = len(folds) + 1
            copied["strategy_id"] = winner["strategy_id"]
            aggregate_trades.append(copied)
        folds.append({
            "fold": len(folds) + 1,
            "training_start": train[0]["timestamp"].isoformat(),
            "training_end": train[-1]["timestamp"].isoformat(),
            "test_start": test[0]["timestamp"].isoformat(),
            "test_end": test[-1]["timestamp"].isoformat(),
            "training_regime": training_regime,
            "selected_strategy": winner["strategy_id"],
            "training_metrics": winner["metrics"],
            "out_of_sample_metrics": test_result["metrics"],
            "status": "evaluated",
        })
        compounded_capital = fold_final
        cursor += step

    evaluated = [item for item in folds if item["status"] == "evaluated"]
    if not evaluated:
        raise ValueError("no walk-forward fold had a strategy with training trades")
    fold_returns = [
        float(item["out_of_sample_metrics"]["total_return_percent"])
        for item in evaluated
    ]
    strategy_selection_counts: dict[str, int] = {}
    for item in evaluated:
        strategy_id = str(item["selected_strategy"])
        strategy_selection_counts[strategy_id] = strategy_selection_counts.get(strategy_id, 0) + 1
    regime_groups: dict[str, list[dict[str, object]]] = {"bullish": [], "bearish": [], "sideways": []}
    for item in evaluated:
        regime_groups[str(item["training_regime"])].append(item)
    regime_performance: dict[str, dict[str, object]] = {}
    for regime, group in regime_groups.items():
        returns = [float(item["out_of_sample_metrics"]["total_return_percent"]) for item in group]
        regime_performance[regime] = {
            "fold_count": len(group),
            "positive_fold_count": sum(1 for value in returns if value > 0),
            "positive_fold_rate_percent": round(sum(1 for value in returns if value > 0) / len(returns) * 100, 4) if returns else 0,
            "average_test_return_percent": round(sum(returns) / len(returns), 4) if returns else 0,
            "compounded_test_return_percent": round((__import__("math").prod(1 + value / 100 for value in returns) - 1) * 100, 4) if returns else 0,
            "average_test_drawdown_percent": round(sum(float(item["out_of_sample_metrics"]["max_drawdown_percent"]) for item in group) / len(group), 4) if group else 0,
        }
    best_fold_return = max(fold_returns)
    worst_fold_return = min(fold_returns)
    pnls = [float(item["net_pnl"]) for item in aggregate_trades]
    wins = [value for value in pnls if value > 0]
    losses = [value for value in pnls if value < 0]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    return {
        "data_status": "user_supplied_historical",
        "provider_verified": False,
        "method": "rolling_train_select_then_non_overlapping_out_of_sample_test",
        "selection_rule": "highest training net return; lower training drawdown and more trades break ties",
        "regime_method": "EMA20 versus EMA50 on training-window closes only; bullish when EMA20 is more than 2% above EMA50, bearish when more than 2% below, otherwise sideways. Test candles are never used for classification.",
        "train_bars": train_bars,
        "test_bars": test_bars,
        "step_bars": step,
        "strategies_considered": list(selected_strategies),
        "fold_count": len(folds),
        "evaluated_fold_count": len(evaluated),
        "skipped_fold_count": len(folds) - len(evaluated),
        "metrics": {
            "initial_capital": round(initial_capital, 4),
            "final_equity": round(compounded_capital, 4),
            "total_return_percent": round((compounded_capital / initial_capital - 1) * 100, 4),
            "trade_count": len(aggregate_trades),
            "win_rate_percent": round(len(wins) / len(pnls) * 100, 4) if pnls else 0,
            "profit_factor": round(gross_profit / gross_loss, 4) if gross_loss else (None if not gross_profit else "infinite"),
            "max_drawdown_percent": _equity_metrics(stitched_equity) if stitched_equity else 0,
            "positive_fold_count": sum(1 for value in fold_returns if value > 0),
            "positive_fold_rate_percent": round(
                sum(1 for value in fold_returns if value > 0) / len(fold_returns) * 100, 4
            ),
            "average_fold_return_percent": round(sum(fold_returns) / len(fold_returns), 4),
            "best_fold_return_percent": round(best_fold_return, 4),
            "worst_fold_return_percent": round(worst_fold_return, 4),
            "strategy_selection_counts": strategy_selection_counts,
            "training_regime_performance": regime_performance,
        },
        "folds": folds,
        "trades": aggregate_trades,
        "equity_curve": stitched_equity,
        "warning": "Walk-forward فقط یک آزمون تاریخی خارج از نمونه است. هر پنجره آزمون مستقل اجرا و بازده پنجره‌ها به‌صورت مرکب زنجیره شده است؛ ۶۰ کندل ابتدایی هر پنجره آزمون برای گرم‌شدن اندیکاتورها داخل همان پنجره استفاده می‌شود. داده ورودی و منبع آن مستقلاً تأیید نشده و هزینه‌ها/محدودیت‌های واقعی بازار ممکن است کامل مدل نشده باشند. نتیجه تضمین‌کننده آینده نیست.",
    }


def run_cost_sensitivity(
    candles: Sequence[Mapping[str, object]],
    *,
    scenarios: Sequence[Mapping[str, object]],
    strategy: str = "ema_rsi",
    initial_capital: float = 100_000_000,
    risk_per_trade: float = 0.01,
    max_position_fraction: float = 0.95,
    atr_period: int = 14,
    stop_atr_multiple: float = 1.5,
    reward_risk_multiple: float = 2.0,
) -> dict[str, object]:
    """Run the same strategy/history under explicit fee and slippage assumptions."""
    if not scenarios or len(scenarios) > 8:
        raise ValueError("one to eight cost scenarios are required")
    scenario_ids = [str(item.get("id", "")).strip() for item in scenarios]
    if any(not item for item in scenario_ids) or len(set(scenario_ids)) != len(scenario_ids):
        raise ValueError("scenario ids must be non-empty and unique")
    common = {
        "initial_capital": initial_capital,
        "risk_per_trade": risk_per_trade,
        "max_position_fraction": max_position_fraction,
        "atr_period": atr_period,
        "stop_atr_multiple": stop_atr_multiple,
        "reward_risk_multiple": reward_risk_multiple,
        "strategy": strategy,
    }
    results: list[dict[str, object]] = []
    for scenario in scenarios:
        try:
            fee_bps = float(scenario["fee_bps"])
            slippage_bps = float(scenario["slippage_bps"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("each scenario requires numeric fee_bps and slippage_bps") from exc
        if not isfinite(fee_bps) or not isfinite(slippage_bps) or fee_bps < 0 or fee_bps > 500 or slippage_bps < 0 or slippage_bps > 1000:
            raise ValueError("scenario fee/slippage values are outside supported limits")
        result = run_backtest(
            candles,
            fee_bps=fee_bps,
            slippage_bps=slippage_bps,
            **common,
        )
        results.append({
            "id": str(scenario["id"]),
            "label": str(scenario.get("label", scenario["id"])),
            "fee_bps_per_side": fee_bps,
            "slippage_bps_per_side": slippage_bps,
            "metrics": result["metrics"],
        })
    return {
        "data_status": "user_supplied_historical",
        "provider_verified": False,
        "strategy_id": strategy,
        "scenario_count": len(results),
        "scenarios": results,
        "liquidity_impact": {
            "status": "not_modelled",
            "reason": "The backtest has no verified order-book depth, executable volume, or market-impact model; no liquidity adjustment was applied.",
        },
        "assumption_note": "Scenario costs are illustrative user-configurable assumptions, not verified Iranian-market fee schedules or execution estimates. Fees and slippage are applied per side.",
        "warning": "All scenarios reuse the same supplied historical candles and strategy. Results are hypothetical, provider verification is false, and historical performance does not predict future results.",
    }

