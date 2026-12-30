import pytest

from app.providers.base import ProviderNotConfiguredError
from app.providers.factory import get_market_data_provider
from app.providers.unavailable import UnavailableMarketDataProvider
from app.providers.tehran_stocks import TehranStocksProvider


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



def test_tehran_stocks_provider_requires_explicit_symbol_universe(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "tehran-stocks")
    monkeypatch.delenv("MARKET_SYMBOLS", raising=False)
    provider = get_market_data_provider()
    assert isinstance(provider, TehranStocksProvider)
    with pytest.raises(ProviderNotConfiguredError, match="MARKET_SYMBOLS"):
        provider.list_symbols()


def test_tehran_stocks_provider_rejects_unsupported_timeframes():
    provider = TehranStocksProvider(symbols=["فولاد"])
    with pytest.raises(ValueError, match="daily"):
        provider.get_candles("فولاد", timeframe="1h")


def test_unknown_provider_name_is_rejected(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "not-a-real-adapter")
    with pytest.raises(RuntimeError, match="not implemented"):
        get_market_data_provider()
