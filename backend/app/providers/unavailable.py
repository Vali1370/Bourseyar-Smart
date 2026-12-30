from __future__ import annotations

from typing import Sequence

from app.providers.base import (
    MarketCandle,
    ProviderNotConfiguredError,
    SymbolInfo,
)


class UnavailableMarketDataProvider:
    """Safe default: never fabricates symbols, prices, or candles."""

    name = "unconfigured"

    def list_symbols(self, market: str = "all") -> Sequence[SymbolInfo]:
        raise ProviderNotConfiguredError(
            "منبع داده بازار پیکربندی نشده است؛ فهرست نمادها قابل دریافت نیست."
        )

    def get_candles(
        self, symbol: str, timeframe: str = "1d", limit: int = 500
    ) -> Sequence[MarketCandle]:
        raise ProviderNotConfiguredError(
            "منبع داده بازار پیکربندی نشده است؛ دریافت کندل امکان‌پذیر نیست."
        )
