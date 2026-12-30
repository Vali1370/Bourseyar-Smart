from __future__ import annotations

import os
from datetime import datetime, time, timezone
from math import isfinite
from typing import Sequence

import tehran_stocks as ts

from app.providers.base import MarketCandle, ProviderNotConfiguredError, SymbolInfo


class TehranStocksProvider:
    """Read-only TSETMC adapter with an explicitly configured symbol universe."""

    name = "tehran-stocks"

    def __init__(self, symbols: Sequence[str] | None = None):
        configured = symbols if symbols is not None else os.getenv("MARKET_SYMBOLS", "").split(",")
        self.symbols = tuple(dict.fromkeys(s.strip() for s in configured if s.strip()))

    def list_symbols(self, market: str = "all") -> Sequence[SymbolInfo]:
        if not self.symbols:
            raise ProviderNotConfiguredError(
                "برای فعال‌سازی فهرست نمادها، MARKET_SYMBOLS را تنظیم کنید؛ "
                "پوشش کامل بازار هنوز احراز نشده است."
            )
        normalized_market = market.strip().lower()
        if normalized_market not in {"all", "tse", "farabourse"}:
            raise ValueError("market must be all, tse, or farabourse")
        results: list[SymbolInfo] = []
        with ts.Client(timeout=15.0, max_retries=2) as client:
            for symbol in self.symbols:
                matches = client.instruments.search(symbol)
                exact = [item for item in matches if item.symbol == symbol]
                if len(exact) != 1:
                    continue
                item = exact[0]
                if normalized_market == "tse" and item.flow != 1:
                    continue
                if normalized_market == "farabourse" and item.flow != 2:
                    continue
                results.append(SymbolInfo(symbol=item.symbol, name=item.name, market=item.market))
        return results

    def get_candles(
        self, symbol: str, timeframe: str = "1d", limit: int = 500
    ) -> Sequence[MarketCandle]:
        if symbol not in self.symbols:
            raise ValueError("symbol must be included in the configured MARKET_SYMBOLS universe")
        if timeframe != "1d":
            raise ValueError("TSETMC adapter currently supports daily candles only")
        if limit < 1 or limit > 5000:
            raise ValueError("limit must be between 1 and 5000")
        with ts.Client(timeout=15.0, max_retries=2) as client:
            bars = client.prices.history(symbol, days=min(limit * 2, 10000), adjusted=True)
        result: list[MarketCandle] = []
        for bar in bars[-limit:]:
            values = (bar.open, bar.high, bar.low, bar.close, bar.volume)
            if any(not isinstance(value, (int, float)) for value in values):
                continue
            if any(not isfinite(value) for value in values):
                continue
            if min(bar.open, bar.high, bar.low, bar.close) <= 0 or bar.volume < 0:
                continue
            if bar.high < max(bar.open, bar.close) or bar.low > min(bar.open, bar.close):
                continue
            if bar.high < bar.low:
                continue
            result.append(
                MarketCandle(
                    timestamp=datetime.combine(bar.date, time.min, tzinfo=timezone.utc),
                    open=float(bar.open),
                    high=float(bar.high),
                    low=float(bar.low),
                    close=float(bar.close),
                    volume=float(bar.volume),
                )
            )
        return result
