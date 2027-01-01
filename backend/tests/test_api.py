import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient
from app.main import AnalysisRequest, SymbolSeries, app

client = TestClient(app)

def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

def test_market_status_is_demo():
    response = client.get("/api/v1/market/status")
    assert response.status_code == 200
    assert response.json()["data_status"] == "demo"



def test_indicator_request_rejects_non_finite_prices():
    with pytest.raises(ValidationError):
        AnalysisRequest(prices=[100, 101, float("nan")])


def test_market_data_quality_endpoint_reports_provider_metadata_only():
    response = client.post(
        "/api/v1/market/data-quality",
        json={
            "source": "sample-provider",
            "as_of": "2026-12-30T12:00:00+00:00",
            "received_symbols": 90,
            "expected_symbols": 100,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["data_status"] == "provider_reported"
    assert body["provider_verified"] is False
    assert body["coverage"]["status"] == "partial"
    assert body["usable_for_market_scan"] is False



def test_market_scan_endpoint_rejects_missing_symbol_data_without_fabricating_prices():
    response = client.post(
        "/api/v1/market/scan",
        json={"expected_symbols": ["AAA"], "series": []},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["data_status"] == "demo"
    assert body["provider_verified"] is False
    assert body["scanned_symbols"] == 0
    assert body["rejected"][0]["reason"] == "missing_data"


def test_market_scan_series_rejects_non_finite_closes():
    with pytest.raises(ValidationError):
        SymbolSeries(
            symbol="AAA",
            source="fixture",
            as_of="2026-12-30T12:00:00+00:00",
            closes=[100] * 29 + [float("nan")],
        )


def test_provider_status_fails_closed_when_no_real_adapter_is_configured(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "unconfigured")
    response = client.get("/api/v1/market/provider-status")
    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is False
    assert body["provider"] == "unconfigured"
    assert body["data_status"] == "unavailable"


def test_provider_status_rejects_unknown_adapter_name(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "imaginary-provider")
    response = client.get("/api/v1/market/provider-status")
    assert response.status_code == 200
    assert response.json()["configured"] is False
    assert "not implemented" in response.json()["message"]


def test_tehran_stocks_provider_status_requires_explicit_universe(monkeypatch):
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "tehran-stocks")
    monkeypatch.delenv("MARKET_SYMBOLS", raising=False)
    response = client.get("/api/v1/market/provider-status")
    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is False
    assert body["data_status"] == "unavailable"
    assert "MARKET_SYMBOLS" in body["message"]



def test_market_symbols_endpoint_returns_configured_provider_unverified(monkeypatch):
    from types import SimpleNamespace
    from app import main

    class FakeProvider:
        name = "test-provider"

        def list_symbols(self, market="all"):
            assert market == "tse"
            return [SimpleNamespace(symbol="فولاد", name="فولاد مبارکه", market="بورس")]

    monkeypatch.setattr(main, "get_market_data_provider", lambda: FakeProvider())
    response = client.get("/api/v1/market/symbols?market=tse")
    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "test-provider"
    assert body["data_status"] == "provider_reported"
    assert body["provider_verified"] is False
    assert body["coverage"] == "configured_universe_only"
    assert body["symbols"][0]["symbol"] == "فولاد"


def test_market_candles_endpoint_returns_provider_data_without_claiming_verification(monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from app import main

    class FakeProvider:
        name = "test-provider"

        def get_candles(self, symbol, timeframe="1d", limit=500):
            assert symbol == "فولاد"
            assert timeframe == "1d"
            assert limit == 2
            return [
                SimpleNamespace(
                    timestamp=datetime(2026, 12, 29, tzinfo=timezone.utc),
                    open=100.0, high=110.0, low=95.0, close=108.0, volume=5000.0,
                )
            ]

    monkeypatch.setattr(main, "get_market_data_provider", lambda: FakeProvider())
    response = client.get("/api/v1/market/candles/فولاد?timeframe=1d&limit=2")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    assert body["candles"][0]["close"] == 108.0
    assert body["data_status"] == "provider_reported"
    assert body["provider_verified"] is False


def test_market_provider_endpoints_fail_closed_when_provider_is_unconfigured(monkeypatch):
    from app import main

    def unavailable():
        raise main.ProviderNotConfiguredError("provider not configured")

    monkeypatch.setattr(main, "get_market_data_provider", unavailable)
    assert client.get("/api/v1/market/symbols").status_code == 503
    assert client.get("/api/v1/market/candles/فولاد").status_code == 503


def test_provider_backed_scan_uses_only_bounded_configured_universe(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from app import main

    class FakeProvider:
        name = "fake-provider"

        def list_symbols(self, market="all"):
            assert market == "all"
            return [
                SimpleNamespace(symbol="AAA"),
                SimpleNamespace(symbol="BBB"),
            ]

        def get_candles(self, symbol, timeframe="1d", limit=500):
            assert symbol == "AAA"
            assert timeframe == "1d"
            assert limit == 40
            now = datetime.now(timezone.utc)
            return [
                SimpleNamespace(
                    timestamp=now - timedelta(minutes=40 - index),
                    open=99.5 + index, high=101.0 + index, low=98.0 + index,
                    close=100.0 + index,
                )
                for index in range(40)
            ]

    monkeypatch.setattr(main, "get_market_data_provider", lambda: FakeProvider())
    response = client.post(
        "/api/v1/market/scan-provider?market=all&max_symbols=1&limit=40&lookback=30"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "fake-provider"
    assert body["data_status"] == "provider_reported"
    assert body["provider_verified"] is False
    assert body["coverage"] == "configured_universe_only"
    assert body["configured_symbols_available"] == 2
    assert body["symbols_selected"] == 1
    assert body["symbol_limit_reached"] is True
    assert body["scan"]["scanned_symbols"] == 1
    assert body["scan"]["candidates"][0]["symbol"] == "AAA"
    assert body["scan"]["candidates"][0]["risk_plan"]["status"] == "illustrative"


def test_provider_backed_scan_marks_per_symbol_fetch_failure(monkeypatch):
    from types import SimpleNamespace
    from app import main

    class FakeProvider:
        name = "fake-provider"

        def list_symbols(self, market="all"):
            return [SimpleNamespace(symbol="AAA")]

        def get_candles(self, symbol, timeframe="1d", limit=500):
            raise TimeoutError("upstream timeout")

    monkeypatch.setattr(main, "get_market_data_provider", lambda: FakeProvider())
    response = client.post("/api/v1/market/scan-provider?max_symbols=1&limit=40&lookback=30")
    assert response.status_code == 200
    body = response.json()
    assert body["scan"]["scanned_symbols"] == 0
    assert body["retrieval_failures"] == [
        {"symbol": "AAA", "reason": "provider_fetch_failed"}
    ]


def test_provider_backed_scan_fails_closed_when_provider_is_unconfigured(monkeypatch):
    from app import main

    def unavailable():
        raise main.ProviderNotConfiguredError("provider not configured")

    monkeypatch.setattr(main, "get_market_data_provider", unavailable)
    response = client.post("/api/v1/market/scan-provider")
    assert response.status_code == 503


def test_provider_backed_scan_rejects_invalid_limits():
    response = client.post("/api/v1/market/scan-provider?max_symbols=101")
    assert response.status_code == 422



def test_provider_backed_scan_defaults_lookback_to_requested_limit(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from app import main

    class FakeProvider:
        name = "fake-provider"

        def list_symbols(self, market="all"):
            return [SimpleNamespace(symbol="AAA")]

        def get_candles(self, symbol, timeframe="1d", limit=500):
            assert limit == 40
            now = datetime.now(timezone.utc)
            return [
                SimpleNamespace(timestamp=now - timedelta(days=40 - index), open=99.5 + index, high=101.0 + index, low=98.0 + index, close=100.0 + index)
                for index in range(40)
            ]

    monkeypatch.setattr(main, "get_market_data_provider", lambda: FakeProvider())
    response = client.post("/api/v1/market/scan-provider?max_symbols=1&limit=40")
    assert response.status_code == 200
    assert response.json()["scan"]["scanned_symbols"] == 1


def test_provider_backed_scan_rejects_explicit_lookback_above_limit():
    response = client.post("/api/v1/market/scan-provider?limit=40&lookback=41")
    assert response.status_code == 422

def test_backtest_api_accepts_timezone_aware_historical_candles():
    from datetime import datetime, timedelta, timezone

    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    candles = []
    closes = [100 + (i % 5) for i in range(65)]
    for index, close in enumerate(closes):
        candles.append({
            "timestamp": (start + timedelta(days=index)).isoformat(),
            "open": close,
            "high": close * 1.01,
            "low": close * 0.99,
            "close": close,
            "volume": 1000,
        })
    response = client.post("/api/v1/backtest/run", json={"candles": candles})
    assert response.status_code == 200
    body = response.json()
    assert body["data_status"] == "user_supplied_historical"
    assert body["provider_verified"] is False
    assert body["metrics"]["initial_capital"] == 100_000_000
    assert body["assumptions"]["short_selling"] is False


def test_backtest_api_rejects_naive_timestamps():
    from datetime import datetime, timedelta, timezone

    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    candles = []
    for index in range(60):
        price = 100 + index
        candles.append({
            "timestamp": (start + timedelta(days=index)).isoformat(),
            "open": price, "high": price + 1, "low": price - 1, "close": price,
        })
    candles[4]["timestamp"] = "2025-01-05T00:00:00"
    response = client.post("/api/v1/backtest/run", json={"candles": candles})
    assert response.status_code == 422


def test_strategy_comparison_endpoint_compares_three_methods_on_same_history():
    from datetime import datetime, timedelta, timezone

    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    candles = []
    closes = [100 + (index % 8) for index in range(70)] + [107 + index * 0.9 for index in range(25)]
    for index, close in enumerate(closes):
        candles.append({
            "timestamp": (start + timedelta(days=index)).isoformat(),
            "open": close, "high": close * 1.02, "low": close * 0.98,
            "close": close, "volume": 1000,
        })
    response = client.post("/api/v1/backtest/compare", json={"candles": candles})
    assert response.status_code == 200
    body = response.json()
    assert body["comparison_count"] == 3
    assert {item["strategy_id"] for item in body["results"]} == {"ema_rsi", "macd", "rsi_reversal"}
    assert body["provider_verified"] is False
    returns = [item["metrics"]["total_return_percent"] for item in body["results"]]
    assert returns == sorted(returns, reverse=True)



def test_walk_forward_api_returns_out_of_sample_fold_details(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app import main

    def fake_walk_forward(candles, **kwargs):
        assert len(candles) == 210
        assert kwargs["train_bars"] == 120
        assert kwargs["test_bars"] == 90
        return {
            "data_status": "user_supplied_historical",
            "provider_verified": False,
            "evaluated_fold_count": 1,
            "folds": [{"fold": 1, "selected_strategy": "macd", "status": "evaluated"}],
            "metrics": {"total_return_percent": 1.25},
        }

    monkeypatch.setattr(main, "run_walk_forward", fake_walk_forward)
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    candles = []
    for index in range(210):
        price = 100 + (index % 9)
        candles.append({
            "timestamp": (start + timedelta(days=index)).isoformat(),
            "open": price, "high": price * 1.01, "low": price * 0.99,
            "close": price, "volume": 1000,
        })
    response = client.post(
        "/api/v1/backtest/walk-forward",
        json={"candles": candles, "train_bars": 120, "test_bars": 90},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["provider_verified"] is False
    assert body["folds"][0]["selected_strategy"] == "macd"


def test_walk_forward_api_rejects_overlapping_test_windows():
    from datetime import datetime, timedelta, timezone
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    candles = []
    for index in range(240):
        price = 100 + (index % 7)
        candles.append({
            "timestamp": (start + timedelta(days=index)).isoformat(),
            "open": price, "high": price + 1, "low": price - 1, "close": price,
        })
    response = client.post(
        "/api/v1/backtest/walk-forward",
        json={"candles": candles, "train_bars": 120, "test_bars": 90, "step_bars": 60},
    )
    assert response.status_code == 422


def test_backtest_sensitivity_endpoint_returns_explicit_cost_scenarios():
    from datetime import datetime, timedelta, timezone

    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    candles = []
    closes = [100 + (index % 7) for index in range(70)] + [107 + index * 1.1 for index in range(20)]
    for index, close in enumerate(closes):
        candles.append({
            "timestamp": (start + timedelta(days=index)).isoformat(),
            "open": close, "high": close * 1.02, "low": close * 0.98,
            "close": close, "volume": 1000,
        })
    response = client.post("/api/v1/backtest/sensitivity", json={"candles": candles, "strategy": "macd"})
    assert response.status_code == 200
    body = response.json()
    assert body["provider_verified"] is False
    assert body["strategy_id"] == "macd"
    assert [item["id"] for item in body["scenarios"]] == ["base", "moderate", "stressed"]
    assert body["liquidity_impact"]["status"] == "not_modelled"
    assert "illustrative" in body["assumption_note"]


def test_backtest_sensitivity_endpoint_rejects_duplicate_scenario_ids():
    from datetime import datetime, timedelta, timezone

    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    candles = []
    for index in range(60):
        price = 100 + (index % 6)
        candles.append({
            "timestamp": (start + timedelta(days=index)).isoformat(),
            "open": price, "high": price + 1, "low": price - 1, "close": price,
        })
    scenarios = [
        {"id": "dup", "label": "One", "fee_bps": 1, "slippage_bps": 2},
        {"id": "dup", "label": "Two", "fee_bps": 3, "slippage_bps": 4},
    ]
    response = client.post("/api/v1/backtest/sensitivity", json={"candles": candles, "scenarios": scenarios})
    assert response.status_code == 422



def test_market_data_quality_endpoint_rejects_far_future_timestamp():
    from datetime import datetime, timedelta, timezone

    future = datetime.now(timezone.utc) + timedelta(minutes=5)
    response = client.post(
        "/api/v1/market/data-quality",
        json={
            "source": "sample-provider",
            "as_of": future.isoformat(),
            "received_symbols": 10,
            "expected_symbols": 10,
        },
    )
    assert response.status_code == 422
    assert "future" in response.json()["detail"]


def test_provider_backed_scan_rejects_duplicate_or_out_of_order_candles(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from app import main

    class FakeProvider:
        name = "fake-provider"

        def list_symbols(self, market="all"):
            return [SimpleNamespace(symbol="AAA")]

        def get_candles(self, symbol, timeframe="1d", limit=500):
            now = datetime.now(timezone.utc)
            rows = [
                SimpleNamespace(timestamp=now - timedelta(days=2), open=100, high=102, low=99, close=101, volume=10),
                SimpleNamespace(timestamp=now - timedelta(days=2), open=101, high=103, low=100, close=102, volume=10),
            ]
            return rows

    monkeypatch.setattr(main, "get_market_data_provider", lambda: FakeProvider())
    response = client.post("/api/v1/market/scan-provider?max_symbols=1&limit=40&lookback=30")
    assert response.status_code == 200
    body = response.json()
    assert body["scan"]["scanned_symbols"] == 0
    assert body["retrieval_failures"] == [
        {"symbol": "AAA", "reason": "invalid_candle_sequence"}
    ]


def test_market_candles_endpoint_returns_bad_gateway_for_duplicate_timestamps(monkeypatch):
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from app import main

    class FakeProvider:
        name = "fake-provider"

        def get_candles(self, symbol, timeframe="1d", limit=500):
            stamp = datetime(2026, 12, 30, tzinfo=timezone.utc)
            return [
                SimpleNamespace(timestamp=stamp, open=100, high=102, low=99, close=101, volume=10),
                SimpleNamespace(timestamp=stamp, open=101, high=103, low=100, close=102, volume=10),
            ]

    monkeypatch.setattr(main, "get_market_data_provider", lambda: FakeProvider())
    response = client.get("/api/v1/market/candles/AAA")
    assert response.status_code == 502



def test_market_candles_endpoint_defaults_missing_volume_and_reports_quality_flags(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from app import main

    class FakeProvider:
        name = "fake-provider"

        def get_candles(self, symbol, timeframe="1d", limit=500):
            start = datetime(2026, 12, 1, tzinfo=timezone.utc)
            return [
                SimpleNamespace(timestamp=start, open=100, high=102, low=99, close=100),
                SimpleNamespace(timestamp=start + timedelta(days=1), open=125, high=127, low=124, close=125),
            ]

    monkeypatch.setattr(main, "get_market_data_provider", lambda: FakeProvider())
    response = client.get("/api/v1/market/candles/AAA")
    assert response.status_code == 200
    body = response.json()
    assert [item["volume"] for item in body["candles"]] == [0, 0]
    assert [flag["code"] for flag in body["quality_flags"]] == [
        "zero_volume",
        "zero_volume",
        "large_close_to_close_change",
    ]
    assert body["provider_verified"] is False
