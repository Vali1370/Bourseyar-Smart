from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

def test_market_status_is_demo():
    response = client.get("/api/v1/market/status")
    assert response.status_code == 200
    assert response.json()["data_status"] == "demo"
