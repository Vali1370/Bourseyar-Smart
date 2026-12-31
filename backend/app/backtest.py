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
