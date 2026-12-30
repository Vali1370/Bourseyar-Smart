from datetime import date
from types import SimpleNamespace

import pytest

from app.providers.base import ProviderNotConfiguredError
from app.providers.tehran_stocks import TehranStocksProvider


class FakeClient:
    def __init__(self, *args, **kwargs):
        self.instruments = SimpleNamespace(search=self.search)
        self.prices = SimpleNamespace(history=self.history)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def search(self, symbol):
        records = {
            "فولاد": [
                SimpleNamespace(symbol="فولاد", name="فولاد مبارکه", market="بورس", flow=1),
                SimpleNamespace(symbol="فولادح", name="نماد مشابه", market="فرابورس", flow=2),
            ],
            "کگل": [
                SimpleNamespace(symbol="کگل", name="گل‌گهر", market="بورس", flow=1)
            ],
        }
        return records.get(symbol, [])

    def history(self, symbol, days, adjusted):
        assert symbol == "فولاد"
        assert days == 6
        assert adjusted is True
        return [
            SimpleNamespace(
                date=date(2026, 12, 28),
                open=100.0, high=112.0, low=98.0, close=110.0, volume=1200,
            ),
            SimpleNamespace(
                date=date(2026, 12, 29),
                open=110.0, high=115.0, low=108.0, close=113.0, volume=1500,
            ),
        ]


def test_symbol_search_keeps_only_exact_matches_and_filters_market(monkeypatch):
    monkeypatch.setattr("app.providers.tehran_stocks.ts.Client", FakeClient)
    provider = TehranStocksProvider(symbols=["فولاد", "کگل"])
    all_symbols = provider.list_symbols()
    assert [item.symbol for item in all_symbols] == ["فولاد", "کگل"]
    assert all_symbols[0].name == "فولاد مبارکه"
    assert [item.symbol for item in provider.list_symbols(market="tse")] == ["فولاد", "کگل"]
    assert provider.list_symbols(market="farabourse") == []


def test_symbol_search_rejects_unknown_market(monkeypatch):
    monkeypatch.setattr("app.providers.tehran_stocks.ts.Client", FakeClient)
    with pytest.raises(ValueError, match="market"):
        TehranStocksProvider(symbols=["فولاد"]).list_symbols(market="iran")


def test_daily_history_maps_to_market_candles(monkeypatch):
    monkeypatch.setattr("app.providers.tehran_stocks.ts.Client", FakeClient)
    candles = TehranStocksProvider(symbols=["فولاد"]).get_candles("فولاد", limit=3)
    assert len(candles) == 2
    assert candles[0].timestamp.isoformat() == "2026-12-28T00:00:00+00:00"
    assert (candles[0].open, candles[0].high, candles[0].low, candles[0].close) == (
        100.0, 112.0, 98.0, 110.0
    )
    assert candles[1].volume == 1500.0


def test_non_finite_and_inconsistent_candles_are_discarded(monkeypatch):
    class InvalidHistoryClient(FakeClient):
        def history(self, symbol, days, adjusted):
            return [
                SimpleNamespace(
                    date=date(2026, 12, 28),
                    open=100.0, high=112.0, low=98.0, close=110.0, volume=1200,
                ),
                SimpleNamespace(
                    date=date(2026, 12, 29),
                    open=110.0, high=float("inf"), low=108.0, close=113.0, volume=1500,
                ),
                SimpleNamespace(
                    date=date(2026, 12, 30),
                    open=110.0, high=111.0, low=108.0, close=113.0, volume=1500,
                ),
            ]

    monkeypatch.setattr("app.providers.tehran_stocks.ts.Client", InvalidHistoryClient)
    candles = TehranStocksProvider(symbols=["فولاد"]).get_candles("فولاد", limit=3)
    assert len(candles) == 1
    assert candles[0].timestamp.date() == date(2026, 12, 28)


def test_history_rejects_symbols_outside_configured_universe(monkeypatch):
    def fail_if_network_is_used(*args, **kwargs):
        raise AssertionError("network client must not be created for an unconfigured symbol")

    monkeypatch.setattr("app.providers.tehran_stocks.ts.Client", fail_if_network_is_used)
    provider = TehranStocksProvider(symbols=["فولاد"])
    with pytest.raises(ValueError, match="configured MARKET_SYMBOLS"):
        provider.get_candles("نماد-دیگر")


def test_history_limit_is_validated_before_network_call(monkeypatch):
    monkeypatch.setattr("app.providers.tehran_stocks.ts.Client", FakeClient)
    with pytest.raises(ValueError, match="limit"):
        TehranStocksProvider(symbols=["فولاد"]).get_candles("فولاد", limit=0)


def test_empty_universe_fails_closed():
    with pytest.raises(ProviderNotConfiguredError, match="MARKET_SYMBOLS"):
        TehranStocksProvider(symbols=[]).list_symbols()
