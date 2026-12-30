from __future__ import annotations

from dataclasses import dataclass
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
