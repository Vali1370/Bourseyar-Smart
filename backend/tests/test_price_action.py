import pytest

from app.price_action import analyze_candles


def candle(o, h, low, c, volume=100):
    return {'open': o, 'high': h, 'low': low, 'close': c, 'volume': volume}


def test_detects_doji_and_volume_spike():
    candles = [candle(10, 11, 9, 10.8, 100), candle(10.8, 11.2, 10, 10.2, 100), candle(10.2, 11, 10, 10.21, 250)]
    result = analyze_candles(candles)
    assert 'doji' in result['patterns']
    assert result['volume']['status'] == 'above_average'
    assert result['data_status'] == 'demo'


def test_rejects_inconsistent_ohlc():
    with pytest.raises(ValueError):
        analyze_candles([candle(10, 9, 8, 8.5)] * 3)


def test_requires_three_candles():
    with pytest.raises(ValueError):
        analyze_candles([candle(10, 11, 9, 10)])
