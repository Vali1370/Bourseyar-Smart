import pytest

from app.providers.base import ProviderNotConfiguredError
from app.providers.factory import get_market_data_provider
from app.providers.unavailable import UnavailableMarketDataProvider


def test_default_provider_is_explicitly_unavailable(monkeypatch):
    monkeypatch.delenv("MARKET_DATA_PROVIDER", raising=False)
    provider = get_market_data_provider()
    assert isinstance(provider, UnavailableMarketDataProvider)
    assert provider.name == "unconfigured"


def test_unavailable_provider_never_returns_fake_symbols_or_prices():
    provider = UnavailableMarketDataProvider()
    with pytest.raises(ProviderNotConfiguredError):
        provider.list_symbols()
    with pytest.raises(ProviderNotConfiguredError):
        provider.get_candles("فولاد")


def test_unknown_provider_name_is_rejected(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "not-a-real-adapter")
    with pytest.raises(RuntimeError, match="not implemented"):
        get_market_data_provider()
