from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from typing import Mapping, Sequence

from app.technical import build_signal
from app.risk import build_atr_risk_plan


def scan_market_snapshot(
    *,
    snapshot: Mapping[str, Mapping[str, object]],
    expected_symbols: Sequence[str],
    now: datetime | None = None,
    max_age_seconds: int = 900,
    min_bars: int = 30,
    lookback: int = 60,
) -> dict[str, object]:
    """Scan caller-supplied symbol data; this function does not fetch or verify market data."""
    if max_age_seconds < 1:
        raise ValueError("max_age_seconds must be positive")
    if min_bars < 30:
        raise ValueError("min_bars must be at least 30")
    if lookback < 10:
        raise ValueError("lookback must be at least 10")

    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("now must include a timezone")

    normalized = [symbol.strip().upper() for symbol in expected_symbols]
    if any(not symbol for symbol in normalized):
        raise ValueError("expected symbols must not be empty")
    if len(set(normalized)) != len(normalized):
        raise ValueError("expected symbols must be unique")

    candidates: list[dict[str, object]] = []
    rejected: list[dict[str, str]] = []

    for symbol in normalized:
        item = snapshot.get(symbol)
        if item is None:
            rejected.append({"symbol": symbol, "reason": "missing_data"})
            continue

        source = str(item.get("source", "")).strip()
        as_of = item.get("as_of")
        closes = item.get("closes")
        candles = item.get("candles")

        if not source:
            rejected.append({"symbol": symbol, "reason": "missing_source"})
            continue
        if not isinstance(as_of, datetime) or as_of.tzinfo is None or as_of.utcoffset() is None:
            rejected.append({"symbol": symbol, "reason": "invalid_timestamp"})
            continue
        age = (current - as_of).total_seconds()
        if age < -60:
            rejected.append({"symbol": symbol, "reason": "future_timestamp"})
            continue
        if age > max_age_seconds:
            rejected.append({"symbol": symbol, "reason": "stale_data"})
            continue
        if not isinstance(closes, (list, tuple)) or len(closes) < min_bars:
            rejected.append({"symbol": symbol, "reason": "insufficient_history"})
            continue
        try:
            prices = [float(value) for value in closes]
        except (TypeError, ValueError):
            rejected.append({"symbol": symbol, "reason": "invalid_prices"})
            continue
        if any(not isfinite(value) or value <= 0 for value in prices):
            rejected.append({"symbol": symbol, "reason": "invalid_prices"})
            continue

        try:
            result = build_signal(prices, lookback=min(lookback, len(prices)))
        except ValueError:
            rejected.append({"symbol": symbol, "reason": "analysis_failed"})
            continue

        candidate = {
            "symbol": symbol,
            "source": source,
            "as_of": as_of.isoformat(),
            "age_seconds": max(0, int(age)),
            "analysis": result,
        }
        if isinstance(candles, (list, tuple)) and candles:
            try:
                candidate["risk_plan"] = build_atr_risk_plan(candles, str(result["action"]))
            except (TypeError, ValueError, KeyError):
                candidate["risk_plan"] = {"status": "unavailable", "message": "کندل‌های OHLC برای محاسبه ATR کافی یا معتبر نیستند."}
        else:
            candidate["risk_plan"] = {"status": "unavailable", "message": "برای محاسبه ATR، داده کامل OHLC لازم است."}
        candidates.append(candidate)

    # Prioritize actionable bullish watchlists, then neutral candidates, then
    # bearish watchlists. Within each group, rank by signal strength.
    action_priority = {"buy_watch": 0, "hold": 1, "sell_watch": 2}
    candidates.sort(
        key=lambda item: (
            action_priority.get(str(item["analysis"]["action"]), 3),
            -int(item["analysis"]["score"])
            if item["analysis"]["action"] == "buy_watch"
            else int(item["analysis"]["score"])
            if item["analysis"]["action"] == "sell_watch"
            else -abs(int(item["analysis"]["score"])),
        )
    )
    for rank, candidate in enumerate(candidates, start=1):
        candidate["rank"] = rank

    return {
        "data_status": "demo",
        "provider_verified": False,
        "expected_symbols": len(normalized),
        "scanned_symbols": len(candidates),
        "rejected_symbols": len(rejected),
        "candidates": candidates,
        "rejected": rejected,
        "warning": "این اسکنر فقط داده‌ی ارسالی فراخواننده را تحلیل می‌کند؛ اتصال به منبع بازار، کامل‌بودن فهرست نمادها و صحت داده‌ها تأیید نشده است.",
    }
