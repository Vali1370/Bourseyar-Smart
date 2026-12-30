# بورس‌یار هوشمند

پروژه‌ی آزمایشی تحلیل تکنیکال بازار بورس و فرابورس ایران با رابط موبایل فارسی و API مبتنی بر FastAPI.

## وضعیت فعلی

- API سلامت و وضعیت بازار
- محاسبه‌ی SMA، EMA، RSI، MACD و Bollinger Bands
- تحلیل مقدماتی روند، سطوح حمایت/مقاومت و امتیاز سیگنال
- تحلیل کندل‌های OHLC، الگوهای پایه (Doji، Hammer/Hanging Man، Shooting Star/Inverted Hammer و Engulfing) و نسبت حجم به میانگین
- وضعیت داده‌ها عمداً `demo` است؛ هنوز منبع داده‌ی معتبر بازار متصل و اعتبارسنجی نشده است.
- خروجی‌های ورود/خروج صرفاً آموزشی‌اند و نباید برای معامله واقعی استفاده شوند.

## اجرای Backend

از پوشه‌ی `backend`:

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

مستندات تعاملی API: `http://127.0.0.1:8000/docs`

## API

- `GET /health`
- `GET /api/v1/market/status`
- `GET /api/v1/watchlist`
- `POST /api/v1/analysis/indicators` با بدنه‌ی `{"prices":[...]}`
- `POST /api/v1/analysis/signal` با حداقل ۳۰ قیمت و بدنه‌ی `{"prices":[...]}`
- `POST /api/v1/analysis/candles` با آرایه‌ی حداقل ۳ کندل شامل `open`، `high`، `low`، `close` و حجم اختیاری `volume`

نمونه‌ی بدنه‌ی کندل:

```json
{
  "candles": [
    {"open": 100, "high": 108, "low": 98, "close": 105, "volume": 1200},
    {"open": 105, "high": 107, "low": 101, "close": 102, "volume": 900},
    {"open": 102, "high": 110, "low": 100, "close": 109, "volume": 1800}
  ]
}
```

## محدودیت‌ها و گام بعدی

الگوهای کندلی قواعد ساده‌ی هندسی دارند و به‌تنهایی سیگنال معامله نیستند. سطوح تکنیکال با pivotهای محلی و روند با میانگین‌های متحرک/تغییر قیمت تخمین زده می‌شوند؛ این نسخه تحلیل چندتایم‌فریمی، تعدیل قیمت، داده‌ی واقعی، اسکن بازار و بک‌تست ندارد. پیش از استفاده‌ی واقعی باید منبع داده‌ی مجاز و پایدار انتخاب شود، زمان دریافت و تازگی داده کنترل شود و نتایج با داده‌ی تاریخی بک‌تست شوند.
