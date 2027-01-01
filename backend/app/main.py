from datetime import datetime, timezone
import os
from math import isfinite
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from app.indicators import sma, ema, rsi, macd, bollinger_bands
from app.technical import build_signal
from app.price_action import analyze_candles
from app.structure import analyze_breakout, analyze_multi_timeframe
from app.data_quality import assess_data_quality
from app.market_scanner import scan_market_snapshot
from app.backtest import run_backtest, run_walk_forward, run_cost_sensitivity
from app.providers.factory import get_market_data_provider
from app.providers.base import ProviderNotConfiguredError, validate_candle_sequence, candle_quality_flags

app = FastAPI(title="Bourseyar Smart API", description="API اولیه بورس‌یار هوشمند", version="0.5.0")


class HealthResponse(BaseModel):
    status: str
    environment: str
    data_mode: str
    timestamp: datetime


class AnalysisRequest(BaseModel):
    prices: list[float] = Field(min_length=2, max_length=5000)

    @field_validator("prices")
    @classmethod
    def validate_prices(cls, values):
        if any(not isfinite(value) or value <= 0 for value in values):
            raise ValueError("prices must contain only finite positive numbers")
        return values
    rsi_period: int = Field(default=14, ge=2, le=100)
    sma_period: int = Field(default=20, ge=2, le=500)
    ema_period: int = Field(default=20, ge=2, le=500)


class SignalRequest(BaseModel):
    prices: list[float] = Field(min_length=30, max_length=5000)
    lookback: int = Field(default=60, ge=10, le=5000)

    @field_validator("prices")
    @classmethod
    def validate_prices(cls, values):
        if any(not isfinite(value) or value <= 0 for value in values):
            raise ValueError("prices must contain only finite positive numbers")
        return values


class Candle(BaseModel):
    open: float = Field(gt=0, allow_inf_nan=False)
    high: float = Field(gt=0, allow_inf_nan=False)
    low: float = Field(gt=0, allow_inf_nan=False)
    close: float = Field(gt=0, allow_inf_nan=False)
    volume: float = Field(default=0, ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_ohlc(self):
        if self.high < max(self.open, self.close, self.low):
            raise ValueError("high must be the highest candle price")
        if self.low > min(self.open, self.close, self.high):
            raise ValueError("low must be the lowest candle price")
        return self


class CandleAnalysisRequest(BaseModel):
    candles: list[Candle] = Field(min_length=3, max_length=5000)

class BacktestCandle(Candle):
    timestamp: datetime


class BacktestRequest(BaseModel):
    candles: list[BacktestCandle] = Field(min_length=60, max_length=5000)
    initial_capital: float = Field(default=100_000_000, gt=0, allow_inf_nan=False)
    risk_per_trade: float = Field(default=0.01, gt=0, le=0.05, allow_inf_nan=False)
    max_position_fraction: float = Field(default=0.95, gt=0, le=1, allow_inf_nan=False)
    fee_bps: float = Field(default=0.5, ge=0, le=500, allow_inf_nan=False)
    slippage_bps: float = Field(default=5.0, ge=0, le=1000, allow_inf_nan=False)
    atr_period: int = Field(default=14, ge=2, le=100)
    stop_atr_multiple: float = Field(default=1.5, gt=0, le=20, allow_inf_nan=False)
    reward_risk_multiple: float = Field(default=2.0, gt=0, le=20, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_ordered_timestamps(self):
        stamps = [item.timestamp for item in self.candles]
        if any(stamp.tzinfo is None or stamp.utcoffset() is None for stamp in stamps):
            raise ValueError("all timestamps must include a timezone")
        if any(stamps[i] >= stamps[i + 1] for i in range(len(stamps) - 1)):
            raise ValueError("timestamps must be strictly increasing")
        return self


class CostScenario(BaseModel):
    id: str = Field(min_length=1, max_length=32, pattern=r"^[a-zA-Z0-9_-]+$")
    label: str = Field(min_length=1, max_length=80)
    fee_bps: float = Field(ge=0, le=500, allow_inf_nan=False)
    slippage_bps: float = Field(ge=0, le=1000, allow_inf_nan=False)


class SensitivityRequest(BacktestRequest):
    strategy: str = Field(default="ema_rsi", pattern=r"^(ema_rsi|macd|rsi_reversal)$")
    scenarios: list[CostScenario] = Field(
        default_factory=lambda: [
            CostScenario(id="base", label="پایه", fee_bps=0.5, slippage_bps=5),
            CostScenario(id="moderate", label="هزینه متوسط", fee_bps=10, slippage_bps=15),
            CostScenario(id="stressed", label="هزینه سنگین", fee_bps=25, slippage_bps=50),
        ],
        min_length=1,
        max_length=8,
    )

    @model_validator(mode="after")
    def validate_scenario_ids(self):
        ids = [item.id for item in self.scenarios]
        if len(set(ids)) != len(ids):
            raise ValueError("scenario ids must be unique")
        return self


class WalkForwardRequest(BacktestRequest):
    train_bars: int = Field(default=120, ge=60, le=5000)
    test_bars: int = Field(default=90, ge=60, le=5000)
    step_bars: int | None = Field(default=None, ge=60, le=5000)
    strategies: list[str] = Field(
        default_factory=lambda: ["ema_rsi", "macd", "rsi_reversal"],
        min_length=1,
        max_length=3,
    )

    @model_validator(mode="after")
    def validate_walk_forward_windows(self):
        step = self.test_bars if self.step_bars is None else self.step_bars
        if step < self.test_bars:
            raise ValueError("step_bars must be greater than or equal to test_bars to avoid overlapping test windows")
        allowed = {"ema_rsi", "macd", "rsi_reversal"}
        if len(set(self.strategies)) != len(self.strategies) or any(item not in allowed for item in self.strategies):
            raise ValueError("strategies must be unique supported strategy ids")
        if len(self.candles) < self.train_bars + self.test_bars:
            raise ValueError("candles must contain at least train_bars + test_bars rows")
        return self


class MultiTimeframeRequest(BaseModel):
    daily: list[float] | None = Field(default=None, min_length=30, max_length=5000)
    weekly: list[float] | None = Field(default=None, min_length=30, max_length=5000)
    monthly: list[float] | None = Field(default=None, min_length=30, max_length=5000)

    @model_validator(mode="after")
    def require_one_timeframe(self):
        if not any((self.daily, self.weekly, self.monthly)):
            raise ValueError("at least one timeframe series is required")
        return self


class BreakoutRequest(BaseModel):
    candles: list[Candle] = Field(min_length=6, max_length=5000)
    lookback: int = Field(default=20, ge=5, le=1000)


class MarketDataQualityRequest(BaseModel):
    source: str = Field(min_length=1, max_length=200)
    as_of: datetime
    received_symbols: int = Field(ge=0, le=100000)
    expected_symbols: int = Field(ge=1, le=100000)
    max_age_seconds: int = Field(default=900, ge=1, le=86400)


class SymbolSeries(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    source: str = Field(min_length=1, max_length=200)
    as_of: datetime
    closes: list[float] = Field(min_length=30, max_length=5000)
    candles: list[Candle] | None = Field(default=None, min_length=14, max_length=5000)

    @field_validator("closes")
    @classmethod
    def validate_closes(cls, values):
        if any(not isfinite(value) or value <= 0 for value in values):
            raise ValueError("closes must contain only finite positive numbers")
        return values


class MarketScanRequest(BaseModel):
    expected_symbols: list[str] = Field(min_length=1, max_length=2000)
    series: list[SymbolSeries] = Field(default_factory=list, max_length=2000)
    max_age_seconds: int = Field(default=900, ge=1, le=86400)
    lookback: int = Field(default=60, ge=10, le=5000)



@app.post("/api/v1/backtest/run")
def run_historical_backtest(request: BacktestRequest):
    try:
        result = run_backtest(
            [item.model_dump() for item in request.candles],
            initial_capital=request.initial_capital,
            risk_per_trade=request.risk_per_trade,
            max_position_fraction=request.max_position_fraction,
            fee_bps=request.fee_bps,
            slippage_bps=request.slippage_bps,
            atr_period=request.atr_period,
            stop_atr_multiple=request.stop_atr_multiple,
            reward_risk_multiple=request.reward_risk_multiple,
        )
        result["as_of"] = datetime.now(timezone.utc).isoformat()
        return result
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@app.post("/api/v1/backtest/walk-forward")
def walk_forward_backtest(request: WalkForwardRequest):
    try:
        result = run_walk_forward(
            [item.model_dump() for item in request.candles],
            train_bars=request.train_bars,
            test_bars=request.test_bars,
            step_bars=request.step_bars,
            initial_capital=request.initial_capital,
            risk_per_trade=request.risk_per_trade,
            max_position_fraction=request.max_position_fraction,
            fee_bps=request.fee_bps,
            slippage_bps=request.slippage_bps,
            atr_period=request.atr_period,
            stop_atr_multiple=request.stop_atr_multiple,
            reward_risk_multiple=request.reward_risk_multiple,
            strategies=request.strategies,
        )
        result["as_of"] = datetime.now(timezone.utc).isoformat()
        return result
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/backtest/compare")
def compare_historical_strategies(request: BacktestRequest):
    strategies = ("ema_rsi", "macd", "rsi_reversal")
    results = []
    try:
        candles = [item.model_dump() for item in request.candles]
        for strategy in strategies:
            result = run_backtest(
                candles,
                initial_capital=request.initial_capital,
                risk_per_trade=request.risk_per_trade,
                max_position_fraction=request.max_position_fraction,
                fee_bps=request.fee_bps,
                slippage_bps=request.slippage_bps,
                atr_period=request.atr_period,
                stop_atr_multiple=request.stop_atr_multiple,
                reward_risk_multiple=request.reward_risk_multiple,
                strategy=strategy,
            )
            results.append({
                "strategy_id": result["strategy_id"],
                "strategy": result["strategy"],
                "metrics": result["metrics"],
                "trade_count": result["metrics"]["trade_count"],
                "data_status": result["data_status"],
                "provider_verified": result["provider_verified"],
            })
        results.sort(
            key=lambda item: (
                item["metrics"]["total_return_percent"],
                -item["metrics"]["max_drawdown_percent"],
            ),
            reverse=True,
        )
        return {
            "data_status": "user_supplied_historical",
            "provider_verified": False,
            "comparison_count": len(results),
            "ranking_basis": "net total return descending; lower drawdown breaks ties",
            "results": results,
            "warning": "مقایسه فقط روی تاریخچه ورودی است؛ هزینه‌ها و محدودیت‌های واقعی بازار ممکن است کامل مدل نشده باشند. رتبه بهتر در گذشته تضمین آینده نیست.",
            "as_of": datetime.now(timezone.utc).isoformat(),
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/backtest/sensitivity")
def backtest_cost_sensitivity(request: SensitivityRequest):
    try:
        result = run_cost_sensitivity(
            [item.model_dump() for item in request.candles],
            scenarios=[item.model_dump() for item in request.scenarios],
            strategy=request.strategy,
            initial_capital=request.initial_capital,
            risk_per_trade=request.risk_per_trade,
            max_position_fraction=request.max_position_fraction,
            atr_period=request.atr_period,
            stop_atr_multiple=request.stop_atr_multiple,
            reward_risk_multiple=request.reward_risk_multiple,
        )
        result["as_of"] = datetime.now(timezone.utc).isoformat()
        return result
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(status="ok", environment=os.getenv("BOURSEYAR_ENV", "development"), data_mode=os.getenv("MARKET_DATA_PROVIDER", "demo"), timestamp=datetime.now(timezone.utc))


@app.get("/api/v1/market/status")
def market_status():
    return {"market": "iran", "coverage": ["بورس", "فرابورس"], "data_status": "demo", "message": "اتصال منبع داده معتبر هنوز پیکربندی نشده است.", "as_of": datetime.now(timezone.utc).isoformat()}


@app.get("/api/v1/watchlist")
def watchlist():
    return {"items": [], "data_status": "demo"}


@app.post("/api/v1/analysis/indicators")
def analyze_indicators(request: AnalysisRequest):
    required = max(request.rsi_period + 1, request.sma_period, request.ema_period, 26)
    if len(request.prices) < required:
        raise HTTPException(status_code=422, detail=f"برای این تنظیمات حداقل {required} قیمت لازم است.")
    try:
        return {"data_status": "demo", "warning": "این محاسبات فقط روی قیمت‌های ورودی انجام شده‌اند؛ منبع و اصالت قیمت‌ها تأیید نشده است.", "rsi": rsi(request.prices, request.rsi_period), "sma": sma(request.prices, request.sma_period), "ema": ema(request.prices, request.ema_period), "macd": macd(request.prices), "bollinger": bollinger_bands(request.prices), "as_of": datetime.now(timezone.utc).isoformat()}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/analysis/signal")
def analyze_signal(request: SignalRequest):
    try:
        result = build_signal(request.prices, request.lookback)
        result["as_of"] = datetime.now(timezone.utc).isoformat()
        return result
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/analysis/candles")
def analyze_candle_patterns(request: CandleAnalysisRequest):
    result = analyze_candles([item.model_dump() for item in request.candles])
    result["as_of"] = datetime.now(timezone.utc).isoformat()
    return result


@app.post("/api/v1/analysis/multi-timeframe")
def analyze_timeframes(request: MultiTimeframeRequest):
    series = {name: getattr(request, name) for name in ("daily", "weekly", "monthly") if getattr(request, name) is not None}
    try:
        result = analyze_multi_timeframe(series)
        result["as_of"] = datetime.now(timezone.utc).isoformat()
        return result
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/analysis/breakout")
def analyze_price_breakout(request: BreakoutRequest):
    try:
        result = analyze_breakout([item.model_dump() for item in request.candles], request.lookback)
        result["as_of"] = datetime.now(timezone.utc).isoformat()
        return result
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc



@app.post("/api/v1/market/data-quality")
def market_data_quality(request: MarketDataQualityRequest):
    try:
        return assess_data_quality(
            source=request.source,
            as_of=request.as_of,
            received_count=request.received_symbols,
            expected_count=request.expected_symbols,
            max_age_seconds=request.max_age_seconds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc



@app.post("/api/v1/market/scan")
def scan_market(request: MarketScanRequest):
    snapshot = {item.symbol.strip().upper(): {
        "source": item.source,
        "as_of": item.as_of,
        "closes": item.closes,
        "candles": [candle.model_dump() for candle in item.candles] if item.candles else None,
    } for item in request.series}
    if len(snapshot) != len(request.series):
        raise HTTPException(status_code=422, detail="duplicate symbol series are not allowed")
    try:
        return scan_market_snapshot(
            snapshot=snapshot,
            expected_symbols=request.expected_symbols,
            max_age_seconds=request.max_age_seconds,
            lookback=request.lookback,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@app.get("/api/v1/market/provider-status")
def market_provider_status():
    try:
        provider = get_market_data_provider()
    except RuntimeError as exc:
        return {
            "configured": False,
            "provider": os.getenv("MARKET_DATA_PROVIDER", "unconfigured"),
            "data_status": "unavailable",
            "message": str(exc),
        }
    if provider.name == "unconfigured":
        return {
            "configured": False,
            "provider": provider.name,
            "data_status": "unavailable",
            "message": "منبع داده واقعی هنوز پیکربندی نشده است؛ هیچ قیمت یا نمادی ساخته نمی‌شود.",
        }
    if provider.name == "tehran-stocks" and not provider.symbols:
        return {
            "configured": False,
            "provider": provider.name,
            "data_status": "unavailable",
            "message": "آداپتور نصب شده اما MARKET_SYMBOLS خالی است؛ پوشش کامل بازار نیز هنوز تأیید نشده است.",
        }
    return {"configured": True, "provider": provider.name, "data_status": "provider_configured"}


@app.get("/api/v1/market/symbols")
def market_symbols(market: str = "all"):
    try:
        provider = get_market_data_provider()
        symbols = provider.list_symbols(market=market)
    except ProviderNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="منبع داده نمادها پاسخ معتبر نداد.") from exc
    return {
        "provider": provider.name,
        "data_status": "provider_reported",
        "provider_verified": False,
        "coverage": "configured_universe_only",
        "symbols": [
            {"symbol": item.symbol, "name": item.name, "market": item.market}
            for item in symbols
        ],
        "count": len(symbols),
        "warning": "این فهرست فقط نمادهای تنظیم‌شده را پوشش می‌دهد و پوشش کامل بورس و فرابورس تأیید نشده است.",
    }


@app.get("/api/v1/market/candles/{symbol}")
def market_candles(symbol: str, timeframe: str = "1d", limit: int = 500):
    try:
        provider = get_market_data_provider()
        candles = provider.get_candles(symbol=symbol, timeframe=timeframe, limit=limit)
    except ProviderNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="دریافت کندل از منبع داده ناموفق بود.") from exc
    try:
        validate_candle_sequence(candles)
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="منبع داده کندل‌های نامعتبر یا نامرتب برگرداند.") from exc
    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "provider": provider.name,
        "data_status": "provider_reported",
        "provider_verified": False,
        "as_of": candles[-1].timestamp.isoformat() if candles else None,
        "candles": [
            {
                "timestamp": item.timestamp.isoformat(),
                "open": item.open,
                "high": item.high,
                "low": item.low,
                "close": item.close,
                "volume": getattr(item, "volume", 0),
            }
            for item in candles
        ],
        "count": len(candles),
        "quality_flags": candle_quality_flags(candles),
        "warning": "داده از Provider دریافت شده اما صحت مستقل منبع و پوشش بازار تأیید نشده است.",
    }

@app.post("/api/v1/market/scan-provider")
def scan_configured_market(
    market: str = "all",
    max_symbols: int = 50,
    limit: int = 500,
    max_age_seconds: int = 604800,
    lookback: int | None = None,
):
    """Fetch and scan only the provider's explicitly configured symbol universe."""
    if lookback is None:
        lookback = min(60, limit)
    if market not in {"all", "tse", "farabourse"}:
        raise HTTPException(status_code=422, detail="market must be all, tse, or farabourse")
    if not 1 <= max_symbols <= 100:
        raise HTTPException(status_code=422, detail="max_symbols must be between 1 and 100")
    if not 30 <= limit <= 5000:
        raise HTTPException(status_code=422, detail="limit must be between 30 and 5000")
    if not 1 <= max_age_seconds <= 2592000:
        raise HTTPException(status_code=422, detail="max_age_seconds must be between 1 and 2592000")
    if not 10 <= lookback <= limit:
        raise HTTPException(status_code=422, detail="lookback must be between 10 and limit")

    try:
        provider = get_market_data_provider()
        symbols = list(provider.list_symbols(market=market))
    except ProviderNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="دریافت فهرست نمادها از منبع داده ناموفق بود.") from exc

    selected = symbols[:max_symbols]
    expected_symbols = [item.symbol.strip().upper() for item in selected]
    if any(not symbol for symbol in expected_symbols) or len(set(expected_symbols)) != len(expected_symbols):
        raise HTTPException(status_code=502, detail="فهرست نمادهای Provider دارای نماد خالی یا تکراری است.")

    snapshot = {}
    retrieval_failures = []
    for symbol in expected_symbols:
        try:
            candles = list(provider.get_candles(symbol=symbol, timeframe="1d", limit=limit))
            if not candles:
                retrieval_failures.append({"symbol": symbol, "reason": "empty_history"})
                continue
            validate_candle_sequence(candles)
            latest = candles[-1]
            snapshot[symbol] = {
                "source": provider.name,
                "as_of": latest.timestamp,
                "closes": [item.close for item in candles],
                "candles": [
                    {"open": item.open, "high": item.high, "low": item.low, "close": item.close}
                    for item in candles
                ],
            }
        except ValueError:
            retrieval_failures.append({"symbol": symbol, "reason": "invalid_candle_sequence"})
        except Exception:
            retrieval_failures.append({"symbol": symbol, "reason": "provider_fetch_failed"})

    try:
        scan = scan_market_snapshot(
            snapshot=snapshot,
            expected_symbols=expected_symbols,
            max_age_seconds=max_age_seconds,
            lookback=lookback,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return {
        "provider": provider.name,
        "data_status": "provider_reported",
        "provider_verified": False,
        "coverage": "configured_universe_only",
        "market": market,
        "configured_symbols_available": len(symbols),
        "symbols_selected": len(expected_symbols),
        "symbol_limit_reached": len(symbols) > len(selected),
        "timeframe": "1d",
        "max_age_seconds": max_age_seconds,
        "retrieval_failures": retrieval_failures,
        "scan": scan,
        "warning": "این اسکن فقط نمادهای موجود در فهرست تنظیم‌شده Provider را بررسی می‌کند؛ پوشش کامل بازار و صحت مستقل داده‌ها تأیید نشده است.",
    }

