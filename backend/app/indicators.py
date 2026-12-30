from __future__ import annotations

from math import sqrt
from typing import Sequence


def _check(values: Sequence[float], period: int) -> list[float]:
    data = [float(v) for v in values]
    if period < 1:
        raise ValueError("period must be positive")
    if len(data) < period:
        raise ValueError("not enough data for requested period")
    return data


def sma(values: Sequence[float], period: int) -> list[float | None]:
    data = _check(values, period)
    out: list[float | None] = [None] * (period - 1)
    out.extend(sum(data[i-period+1:i+1]) / period for i in range(period - 1, len(data)))
    return out


def ema(values: Sequence[float], period: int) -> list[float | None]:
    data = _check(values, period)
    alpha = 2 / (period + 1)
    seed = sum(data[:period]) / period
    out: list[float | None] = [None] * (period - 1) + [seed]
    current = seed
    for value in data[period:]:
        current = alpha * value + (1 - alpha) * current
        out.append(current)
    return out


def rsi(values: Sequence[float], period: int = 14) -> list[float | None]:
    data = _check(values, period + 1)
    gains = [max(data[i] - data[i-1], 0.0) for i in range(1, len(data))]
    losses = [max(data[i-1] - data[i], 0.0) for i in range(1, len(data))]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    out: list[float | None] = [None] * period

    def value(gain: float, loss: float) -> float:
        if loss == 0:
            return 100.0 if gain > 0 else 50.0
        rs = gain / loss
        return 100 - 100 / (1 + rs)

    out.append(value(avg_gain, avg_loss))
    for i in range(period, len(gains)):
        avg_gain = ((period - 1) * avg_gain + gains[i]) / period
        avg_loss = ((period - 1) * avg_loss + losses[i]) / period
        out.append(value(avg_gain, avg_loss))
    return out


def macd(values: Sequence[float], fast: int = 12, slow: int = 26, signal: int = 9) -> dict[str, list[float | None]]:
    data = _check(values, slow)
    if fast >= slow:
        raise ValueError("fast period must be less than slow period")
    fast_line = ema(data, fast)
    slow_line = ema(data, slow)
    line = [None if a is None or b is None else a - b for a, b in zip(fast_line, slow_line)]
    valid = [x for x in line if x is not None]
    signal_valid = ema(valid, signal) if len(valid) >= signal else [None] * len(valid)
    signal_line: list[float | None] = [None] * (len(line) - len(valid)) + signal_valid
    histogram = [None if a is None or b is None else a - b for a, b in zip(line, signal_line)]
    return {"macd": line, "signal": signal_line, "histogram": histogram}


def bollinger_bands(values: Sequence[float], period: int = 20, deviations: float = 2.0) -> dict[str, list[float | None]]:
    data = _check(values, period)
    if deviations <= 0:
        raise ValueError("deviations must be positive")
    middle: list[float | None] = [None] * (period - 1)
    upper: list[float | None] = [None] * (period - 1)
    lower: list[float | None] = [None] * (period - 1)
    for i in range(period - 1, len(data)):
        window = data[i-period+1:i+1]
        mean = sum(window) / period
        variance = sum((x - mean) ** 2 for x in window) / period
        width = deviations * sqrt(variance)
        middle.append(mean)
        upper.append(mean + width)
        lower.append(mean - width)
    return {"middle": middle, "upper": upper, "lower": lower}
