import pytest
from app.indicators import sma, ema, rsi, macd, bollinger_bands


def test_sma():
    assert sma([1, 2, 3, 4], 2) == [None, 1.5, 2.5, 3.5]


def test_ema_has_expected_length():
    assert len(ema(list(range(1, 31)), 5)) == 30


def test_rsi_is_bounded():
    values = rsi([float(i) for i in range(20)], 5)
    assert values[-1] == 100.0


def test_macd_outputs_aligned_series():
    result = macd([float(i) for i in range(1, 61)])
    assert len(result["macd"]) == 60
    assert len(result["signal"]) == 60
    assert len(result["histogram"]) == 60


def test_bollinger_bands_order():
    result = bollinger_bands([float(i) for i in range(1, 25)], 5)
    assert result["lower"][-1] < result["middle"][-1] < result["upper"][-1]


def test_invalid_period():
    with pytest.raises(ValueError):
        sma([1, 2], 0)
