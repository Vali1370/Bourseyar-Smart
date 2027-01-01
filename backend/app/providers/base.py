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
