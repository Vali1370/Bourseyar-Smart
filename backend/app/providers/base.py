from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from datetime import datetime
from typing import Protocol, Sequence


@dataclass(frozen=True)
class MarketCandle:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True)
class SymbolInfo:
    symbol: str
    name: str | None = None
    market: str | None = None


class MarketDataProvider(Protocol):
    """Contract every real market-data adapter must implement."""

    name: str

    def list_symbols(self, market: str = "all") -> Sequence[SymbolInfo]: ...

    def get_candles(
        self, symbol: str, timeframe: str = "1d", limit: int = 500
    ) -> Sequence[MarketCandle]: ...


class ProviderNotConfiguredError(RuntimeError):
    """Raised when no real market-data adapter has been configured."""


def validate_candle_sequence(candles: Sequence[MarketCandle]) -> None:
    """Reject provider candles with invalid values or non-strict timestamp ordering."""
    previous: datetime | None = None
    for candle in candles:
        stamp = candle.timestamp
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError("candle timestamps must include a timezone")
        if previous is not None and stamp <= previous:
            raise ValueError("candle timestamps must be strictly increasing and unique")
        # Match the API Candle model: omitted volume is represented as zero.
        volume = getattr(candle, "volume", 0)
        values = (candle.open, candle.high, candle.low, candle.close, volume)
        if any(not isinstance(value, (int, float)) or not isfinite(value) for value in values):
            raise ValueError("candle values must be finite numbers")
        if min(candle.open, candle.high, candle.low, candle.close) <= 0 or volume < 0:
            raise ValueError("candle prices must be positive and volume must not be negative")
        if candle.high < max(candle.open, candle.close, candle.low) or candle.low > min(candle.open, candle.close, candle.high):
            raise ValueError("candle OHLC values are inconsistent")
        previous = stamp



def candle_quality_flags(
    candles: Sequence[MarketCandle], gap_threshold_percent: float = 20.0
) -> list[dict[str, object]]:
    """Return diagnostic warnings without treating unusual but possible candles as invalid."""
    if not isinstance(gap_threshold_percent, (int, float)) or not isfinite(gap_threshold_percent) or gap_threshold_percent <= 0:
        raise ValueError("gap_threshold_percent must be a finite positive number")

    flags: list[dict[str, object]] = []
    previous_close: float | None = None
    for index, candle in enumerate(candles):
        volume = getattr(candle, "volume", 0)
        if volume == 0:
            flags.append({
                "code": "zero_volume",
                "index": index,
                "timestamp": candle.timestamp.isoformat(),
                "message": "حجم این کندل صفر یا در دادهٔ منبع ثبت‌نشده است؛ به‌تنهایی نشانهٔ خرابی داده نیست.",
            })
        if previous_close is not None:
            gap_percent = abs((candle.close - previous_close) / previous_close) * 100
            if gap_percent >= gap_threshold_percent:
                flags.append({
                    "code": "large_close_to_close_change",
                    "index": index,
                    "timestamp": candle.timestamp.isoformat(),
                    "observed_percent": round(gap_percent, 4),
                    "threshold_percent": float(gap_threshold_percent),
                    "message": "تغییر بزرگ قیمت پایانی نسبت به کندل قبل؛ تعدیل، توقف نماد یا رویداد شرکتی را بررسی کنید.",
                })
        previous_close = candle.close
    return flags
