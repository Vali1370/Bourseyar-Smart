from __future__ import annotations

from math import isfinite
from statistics import mean
from typing import Sequence


def analyze_candles(candles: Sequence[dict[str, float]]) -> dict[str, object]:
    if len(candles) < 3:
        raise ValueError('at least 3 candles are required')
    normalized = []
    for candle in candles:
        try:
            o, h, low, c = (float(candle[k]) for k in ('open', 'high', 'low', 'close'))
            volume = float(candle.get('volume', 0))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError('each candle needs numeric OHLC values') from exc
        if any(not isfinite(v) for v in (o, h, low, c, volume)):
            raise ValueError('candle values must be finite')
        if min(o, h, low, c) <= 0 or volume < 0:
            raise ValueError('prices must be positive and volume cannot be negative')
        if h < max(o, c, low) or low > min(o, c, h):
            raise ValueError('candle high/low values are inconsistent')
        normalized.append({'open': o, 'high': h, 'low': low, 'close': c, 'volume': volume})

    previous, latest = normalized[-2], normalized[-1]
    body = abs(latest['close'] - latest['open'])
    span = latest['high'] - latest['low']
    upper = latest['high'] - max(latest['open'], latest['close'])
    lower = min(latest['open'], latest['close']) - latest['low']
    patterns = []
    if span > 0 and body / span <= 0.1:
        patterns.append('doji')
    if body > 0 and lower >= body * 2 and upper <= body:
        patterns.append('hammer_or_hanging_man')
    if body > 0 and upper >= body * 2 and lower <= body:
        patterns.append('shooting_star_or_inverted_hammer')
    prev_bull = previous['close'] > previous['open']
    curr_bull = latest['close'] > latest['open']
    if prev_bull != curr_bull and min(previous['open'], previous['close']) <= min(latest['open'], latest['close']) and max(previous['open'], previous['close']) >= max(latest['open'], latest['close']):
        patterns.append('engulfing')

    volumes = [item['volume'] for item in normalized[:-1] if item['volume'] > 0]
    latest_volume = latest['volume']
    average_volume = mean(volumes[-20:]) if volumes else None
    ratio = latest_volume / average_volume if average_volume else None
    return {
        'latest_candle': 'bullish' if curr_bull else 'bearish' if latest['close'] < latest['open'] else 'neutral',
        'patterns': patterns,
        'volume': {
            'latest': round(latest_volume, 3),
            'average_previous': round(average_volume, 3) if average_volume is not None else None,
            'ratio_to_average': round(ratio, 3) if ratio is not None else None,
            'status': 'above_average' if ratio is not None and ratio >= 1.5 else 'below_average' if ratio is not None and ratio <= 0.5 else 'normal_or_unavailable',
        },
        'data_status': 'demo',
        'warning': 'الگوهای کندلی و حجم صرفاً از کندل‌های ارسالی محاسبه شده‌اند؛ کیفیت، تعدیل و منبع داده تأیید نشده است.',
    }
