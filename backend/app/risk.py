from __future__ import annotations

from math import isfinite
from statistics import mean
from typing import Mapping, Sequence


def average_true_range(candles: Sequence[Mapping[str, object]], period: int = 14) -> float:
    """Calculate the simple average of the latest period true ranges."""
    if period < 2:
        raise ValueError("period must be at least 2")
    if len(candles) < period:
        raise ValueError(f"at least {period} candles are required")

    parsed: list[tuple[float, float, float, float]] = []
    for candle in candles:
        try:
            high = float(candle["high"])
            low = float(candle["low"])
            close = float(candle["close"])
            open_price = float(candle.get("open", close))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("candles must contain numeric OHLC values") from exc
        values = (open_price, high, low, close)
        if any(not isfinite(value) or value <= 0 for value in values):
            raise ValueError("OHLC values must be finite and positive")
        if high < max(open_price, low, close) or low > min(open_price, high, close):
            raise ValueError("inconsistent OHLC candle")
        parsed.append(values)

    true_ranges: list[float] = []
    previous_close: float | None = None
    for _, high, low, close in parsed:
        if previous_close is None:
            true_range = high - low
        else:
            true_range = max(high - low, abs(high - previous_close), abs(low - previous_close))
        true_ranges.append(true_range)
        previous_close = close

    value = mean(true_ranges[-period:])
    if not isfinite(value) or value <= 0:
        raise ValueError("ATR could not be calculated from these candles")
    return value


def build_atr_risk_plan(
    candles: Sequence[Mapping[str, object]],
    action: str,
    *,
    period: int = 14,
    stop_atr_multiple: float = 1.5,
    reward_risk_multiple: float = 2.0,
) -> dict[str, object]:
    """Return an illustrative volatility-based plan, never a trade instruction."""
    if action not in {"buy_watch", "sell_watch"}:
        return {
            "status": "not_actionable",
            "method": f"ATR({period})",
            "message": "برای وضعیت خنثی، برنامه ورود/خروج ساخته نمی‌شود.",
        }
    if not isfinite(stop_atr_multiple) or stop_atr_multiple <= 0:
        raise ValueError("stop_atr_multiple must be finite and positive")
    if not isfinite(reward_risk_multiple) or reward_risk_multiple <= 0:
        raise ValueError("reward_risk_multiple must be finite and positive")

    atr = average_true_range(candles, period)
    entry = float(candles[-1]["close"])
    risk_distance = atr * stop_atr_multiple
    reward_distance = risk_distance * reward_risk_multiple

    if action == "buy_watch":
        stop = entry - risk_distance
        target = entry + reward_distance
        direction = "bullish_scenario"
    else:
        stop = entry + risk_distance
        target = entry - reward_distance
        direction = "bearish_scenario"

    if stop <= 0 or target <= 0:
        raise ValueError("ATR risk levels are not valid positive prices")

    return {
        "status": "illustrative",
        "scenario": direction,
        "method": f"ATR({period})",
        "entry_reference": round(entry, 4),
        "atr": round(atr, 4),
        "stop_loss": round(stop, 4),
        "target": round(target, 4),
        "stop_atr_multiple": stop_atr_multiple,
        "reward_risk_ratio": reward_risk_multiple,
        "warning": "سطوح صرفاً سناریوی آموزشی بر پایه ATR هستند؛ کارمزد، صف، شکاف قیمت، نقدشوندگی و اعتبار داده لحاظ نشده‌اند.",
    }
