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
