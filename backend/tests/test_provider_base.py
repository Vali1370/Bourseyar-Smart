from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.providers.base import candle_quality_flags, validate_candle_sequence


def make_candle(index, close, volume=10):
    stamp = datetime(2026, 12, 1, tzinfo=timezone.utc) + timedelta(days=index)
    return SimpleNamespace(
        timestamp=stamp,
        open=close,
        high=close + 1,
        low=close - 1,
        close=close,
        volume=volume,
    )


def test_zero_volume_is_a_warning_not_a_structural_validation_error():
    candles = [make_candle(0, 100, volume=0), make_candle(1, 101)]
    validate_candle_sequence(candles)
    flags = candle_quality_flags(candles)
    assert [flag["code"] for flag in flags] == ["zero_volume"]
    assert flags[0]["index"] == 0


def test_large_close_change_is_reported_as_warning_not_rejected():
    candles = [make_candle(0, 100), make_candle(1, 125)]
    validate_candle_sequence(candles)
    flags = candle_quality_flags(candles, gap_threshold_percent=20)
    assert len(flags) == 1
    assert flags[0]["code"] == "large_close_to_close_change"
    assert flags[0]["observed_percent"] == 25.0


def test_small_close_change_does_not_create_gap_warning():
    flags = candle_quality_flags([make_candle(0, 100), make_candle(1, 105)])
    assert flags == []


def test_gap_threshold_must_be_finite_and_positive():
    with pytest.raises(ValueError):
        candle_quality_flags([make_candle(0, 100)], gap_threshold_percent=0)
    with pytest.raises(ValueError):
        candle_quality_flags([make_candle(0, 100)], gap_threshold_percent=float("nan"))
