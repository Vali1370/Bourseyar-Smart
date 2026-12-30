from __future__ import annotations

from math import isfinite
from statistics import mean
from typing import Sequence

from app.indicators import ema, rsi, sma


def _validated_prices(values: Sequence[float]) -> list[float]:
    data = [float(value) for value in values]
    if len(data) < 30:
        raise ValueError("at least 30 prices are required")
    if any(not isfinite(value) or value <= 0 for value in data):
        raise ValueError("prices must be finite positive numbers")
    return data


def support_resistance(values: Sequence[float], lookback: int = 60, window: int = 2) -> dict[str, list[float]]:
    data = _validated_prices(values)
    if lookback < 10 or lookback > len(data):
        raise ValueError("lookback must be between 10 and the number of prices")
    if window < 1 or window > 10:
        raise ValueError("window must be between 1 and 10")
    sample = data[-lookback:]
    lows: list[float] = []
    highs: list[float] = []
    for i in range(window, len(sample) - window):
        section = sample[i-window:i+window+1]
        if sample[i] == min(section):
            lows.append(sample[i])
        if sample[i] == max(section):
            highs.append(sample[i])
    current = data[-1]
    supports = sorted({round(x, 4) for x in lows if x <= current}, reverse=True)[:5]
    resistances = sorted({round(x, 4) for x in highs if x >= current})[:5]
    return {"support": supports, "resistance": resistances}


def trend_analysis(values: Sequence[float]) -> dict[str, float | str]:
    data = _validated_prices(values)
    short = sma(data, 20)[-1]
    long = sma(data, 50)[-1] if len(data) >= 50 else mean(data[-30:])
    change = (data[-1] / data[-21] - 1) * 100
    if data[-1] > short and short > long and change > 1:
        direction = "bullish"
    elif data[-1] < short and short < long and change < -1:
        direction = "bearish"
    else:
        direction = "sideways"
    return {
        "direction": direction,
        "change_20_period_percent": round(change, 3),
        "sma_20": round(short, 4),
        "reference_average": round(long, 4),
    }


def build_signal(values: Sequence[float], lookback: int = 60) -> dict[str, object]:
    data = _validated_prices(values)
    current = data[-1]
    rsi_value = rsi(data, 14)[-1]
    fast = ema(data, 12)[-1]
    slow = ema(data, 26)[-1]
    trend = trend_analysis(data)
    if lookback > len(data):
        raise ValueError("lookback cannot exceed the number of prices")
    levels = support_resistance(data, lookback=min(lookback, len(data)))
    score = 0
    reasons: list[str] = []
    if trend["direction"] == "bullish":
        score += 30
        reasons.append("روند کوتاه‌مدت صعودی است")
    elif trend["direction"] == "bearish":
        score -= 30
        reasons.append("روند کوتاه‌مدت نزولی است")
    if fast is not None and slow is not None:
        if fast > slow:
            score += 20
            reasons.append("EMA12 بالاتر از EMA26 است")
        else:
            score -= 20
            reasons.append("EMA12 پایین‌تر از EMA26 است")
    if rsi_value is not None:
        if 50 <= rsi_value <= 68:
            score += 20
            reasons.append("RSI از مومنتوم مثبت و غیر افراطی حمایت می‌کند")
        elif rsi_value < 35:
            score += 10
            reasons.append("RSI در محدوده پایین قرار دارد؛ برگشت هنوز تأیید نشده است")
        elif rsi_value > 72:
            score -= 10
            reasons.append("RSI بالا است و ریسک اصلاح افزایش یافته")
    action = "buy_watch" if score >= 40 else "sell_watch" if score <= -40 else "hold"
    support = levels["support"][0] if levels["support"] else None
    resistance = levels["resistance"][0] if levels["resistance"] else None
    stop_loss = round(support * 0.98, 4) if support is not None else None
    target = round(resistance, 4) if resistance is not None else None
    risk_reward = None
    if stop_loss is not None and target is not None and current > stop_loss:
        risk = current - stop_loss
        reward = target - current
        if risk > 0 and reward > 0:
            risk_reward = round(reward / risk, 2)
    return {
        "action": action,
        "score": score,
        "confidence": min(85, abs(score) + 20),
        "current_price": round(current, 4),
        "rsi_14": round(rsi_value, 3) if rsi_value is not None else None,
        "trend": trend,
        "levels": levels,
        "illustrative_stop_loss": stop_loss,
        "illustrative_target": target,
        "risk_reward": risk_reward,
        "reasons": reasons,
        "data_status": "demo",
        "warning": "سیگنال صرفاً آموزشی و محاسبه‌شده از داده ورودی است؛ قیمت‌ها و منبع داده تأیید نشده‌اند و توصیه سرمایه‌گذاری نیست.",
    }
