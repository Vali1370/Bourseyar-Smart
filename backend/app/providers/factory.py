from __future__ import annotations

import os

from app.providers.unavailable import UnavailableMarketDataProvider
from app.providers.tehran_stocks import TehranStocksProvider


def get_market_data_provider():
    """Return only an explicitly implemented provider; fail closed otherwise."""
    provider_name = os.getenv("MARKET_DATA_PROVIDER", "unconfigured").strip().lower()
    if provider_name in {"", "demo", "none", "unconfigured"}:
        return UnavailableMarketDataProvider()
    if provider_name in {"tehran-stocks", "tehran_stocks"}:
        return TehranStocksProvider()
    raise RuntimeError(
        f"MARKET_DATA_PROVIDER={provider_name!r} is not implemented; refusing to serve unverified data."
    )
