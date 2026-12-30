from __future__ import annotations

import os

from app.providers.unavailable import UnavailableMarketDataProvider


def get_market_data_provider():
    """Return only an explicitly implemented provider; fail closed otherwise."""
    provider_name = os.getenv("MARKET_DATA_PROVIDER", "unconfigured").strip().lower()
    if provider_name in {"", "demo", "none", "unconfigured"}:
        return UnavailableMarketDataProvider()
    raise RuntimeError(
        f"MARKET_DATA_PROVIDER={provider_name!r} is not implemented; refusing to serve unverified data."
    )
