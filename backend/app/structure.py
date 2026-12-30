from __future__ import annotations

from math import isfinite
from typing import Sequence

from app.technical import trend_analysis


def analyze_multi_timeframe(series: dict[str, Sequence[float]]) -> dict[str, object]:
    if not series:
        raise ValueError("at least one timeframe is required")
    allowed = {"daily", "weekly", "monthly"}
    unknown = set(series) - allowed
    if unknown:
        raise ValueError(f"unsupported timeframes: {', '.join(sorted(unknown))}")
    results = {name: trend_analysis(values) for name, values in series.items()}
    directions = [item["direction"] for item in results.values()]
    bullish = directions.count("bullish")
    bearish = directions.count("bearish")
    if bullish == len(directions):
        consensus = "bullish"
    elif bearish == len(directions):
        consensus = "bearish"
    elif bullish > bearish:
        consensus = "mixed_bullish"
    elif bearish > bullish:
        consensus = "mixed_bearish"
    else:
        consensus = "mixed"
    return {
        "timeframes": results,
        "consensus": consensus,
        "agreement_count": max(bullish, bearish),
        "timeframe_count": len(directions),
        "data_status": "demo",
        "warning": "بازه‌ها از آرایه‌های ارسالی کاربر تحلیل شده‌اند؛ هم‌زمانی، تقویم و منبع داده کنترل نشده است.",
    }


def analyze_breakout(candles: Sequence[dict[str, float]], lookback: int = 20) -> dict[str, object]:
    if lookback < 5 or len(candles) < lookback + 1:
        raise ValueError("at least lookback + 1 candles are required and lookback must be >= 5")
    normalized = []
    for candle in candles:
        try:
            o, h, low, c = (float(candle[k]) for k in ("open", "high", "low", "close"))
            volume = float(candle.get("volume", 0))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("each candle needs numeric OHLC values") from exc
        if any(not isfinite(v) for v in (o, h, low, c, volume)):
            raise ValueError("candle values must be finite")
        if min(o, h, low, c) <= 0 or volume < 0 or h < max(o, c, low) or low > min(o, c, h):
            raise ValueError("invalid OHLC or volume values")
        normalized.append({"open": o, "high": h, "low": low, "close": c, "volume": volume})

    prior = normalized[-lookback-1:-1]
    latest = normalized[-1]
    ceiling = max(item["high"] for item in prior)
    floor = min(item["low"] for item in prior)
    if latest["close"] > ceiling:
        state = "bullish_close_breakout"
    elif latest["close"] < floor:
        state = "bearish_close_breakdown"
    elif latest["high"] > ceiling:
        state = "possible_bullish_false_breakout"
    elif latest["low"] < floor:
        state = "possible_bearish_false_breakdown"
    else:
        state = "no_breakout"

    previous_volumes = [item["volume"] for item in prior if item["volume"] > 0]
    average_volume = sum(previous_volumes) / len(previous_volumes) if previous_volumes else None
    volume_ratio = latest["volume"] / average_volume if average_volume else None
    return {
        "state": state,
        "prior_range_high": round(ceiling, 4),
        "prior_range_low": round(floor, 4),
        "latest_close": round(latest["close"], 4),
        "volume_ratio": round(volume_ratio, 3) if volume_ratio is not None else None,
        "volume_confirmation": volume_ratio is not None and volume_ratio >= 1.5,
        "data_status": "demo",
        "warning": "شکست صرفاً با OHLC ورودی ارزیابی شده و برای تأیید به داده معتبر، نقدشوندگی و آزمون تاریخی نیاز دارد.",
    }
