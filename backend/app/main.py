from datetime import datetime, timezone
import os
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="Bourseyar Smart API", description="API اولیه بورس‌یار هوشمند", version="0.1.0")

class HealthResponse(BaseModel):
    status: str
    environment: str
    data_mode: str
    timestamp: datetime

@app.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(
        status="ok",
        environment=os.getenv("BOURSEYAR_ENV", "development"),
        data_mode=os.getenv("MARKET_DATA_PROVIDER", "demo"),
        timestamp=datetime.now(timezone.utc),
    )

@app.get("/api/v1/market/status")
def market_status():
    return {
        "market": "iran",
        "coverage": ["بورس", "فرابورس"],
        "data_status": "demo",
        "message": "اتصال منبع داده معتبر هنوز پیکربندی نشده است.",
        "as_of": datetime.now(timezone.utc).isoformat(),
    }

@app.get("/api/v1/watchlist")
def watchlist():
    return {"items": [], "data_status": "demo"}
