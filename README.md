# بورس‌یار هوشمند

پروژه‌ی آزمایشی تحلیل تکنیکال بازار بورس و فرابورس ایران با رابط موبایل فارسی و API مبتنی بر FastAPI.

## وضعیت فعلی

- API سلامت و وضعیت بازار
- محاسبه‌ی SMA، EMA، RSI، MACD و Bollinger Bands
- تحلیل مقدماتی روند، سطوح حمایت/مقاومت و امتیاز سیگنال
- تحلیل کندل‌های OHLC، الگوهای پایه و نسبت حجم به میانگین
- تحلیل چندبازه‌ای روزانه، هفتگی و ماهانه روی سری‌های قیمت ارسالی
- تشخیص شکست صعودی/نزولی با بسته‌شدن کندل بیرون محدوده و شکست احتمالی ناموفق با سایه‌ی کندل
- وضعیت داده‌ها عمداً `demo` است؛ هنوز منبع داده‌ی معتبر بازار متصل و اعتبارسنجی نشده است.\n- قرارداد استاندارد Provider برای فهرست نمادها و کندل‌ها اضافه شده؛ پیاده‌سازی پیش‌فرض عمداً unavailable است و هیچ داده‌ی ساختگی تولید نمی‌کند.\n- مسیر CI برای اجرای compile check و pytest روی push و pull request اضافه شده است.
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
- `GET /api/v1/market/status`\n- `GET /api/v1/market/provider-status` برای نمایش وضعیت پیکربندی Provider؛ نام Provider ناشناخته پذیرفته نمی‌شود.
- `GET /api/v1/market/symbols?market=all|tse|farabourse` برای دریافت نمادهای صریحاً تنظیم‌شده از Provider؛ پاسخ `provider_verified: false` دارد و ادعای پوشش کامل بازار نمی‌کند.
- `GET /api/v1/market/candles/{symbol}?timeframe=1d&limit=500` برای دریافت کندل روزانه از Provider؛ پاسخ به‌صراحت تأیید مستقل داده را ادعا نمی‌کند.
- `GET /api/v1/watchlist`
- `POST /api/v1/analysis/indicators`
- `POST /api/v1/analysis/signal`
- `POST /api/v1/analysis/candles`
- `POST /api/v1/analysis/multi-timeframe` با یک یا چند آرایه از `daily`، `weekly` و `monthly`؛ هر آرایه حداقل ۳۰ قیمت دارد.
- `POST /api/v1/analysis/breakout` با حداقل ۶ کندل OHLC و پارامتر اختیاری `lookback` (پیش‌فرض ۲۰).
- `POST /api/v1/market/data-quality` برای سنجش تازگی timestamp و درصد پوشش نمادهای گزارش‌شده توسط منبع؛ پاسخ صریحاً `provider_verified: false` دارد و اعتبار منبع را اثبات نمی‌کند.
- `POST /api/v1/market/scan` برای اسکن آزمایشی چندنمادی روی سری قیمت‌هایی که فراخواننده ارسال می‌کند؛ داده‌ی نمادهای غایب، قدیمی یا نامعتبر رد می‌شود و این endpoint هنوز خودش به بازار وصل نیست.

## تنظیم Provider آزمایشی

برای اجرای محدود و دستی آداپتور TSETMC، پس از بررسی شرایط استفاده از داده می‌توان در محیط backend این متغیرها را تنظیم کرد:

```dotenv
MARKET_DATA_PROVIDER=tehran-stocks
MARKET_SYMBOLS=فولاد,فملی,کگل
```

این فهرست صرفاً نمونه‌ای از چند نماد است، نه universe کامل بورس و فرابورس. Endpointهای نماد و کندل، داده را با برچسب `provider_reported` و `provider_verified: false` برمی‌گردانند. تا زمان بررسی اتصال واقعی، تازگی و مجوز استفاده، خروجی نباید مبنای معامله واقعی قرار گیرد.

## قرارداد منبع داده\n\nرابط `app.providers.base.MarketDataProvider` دو عملیات `list_symbols` و `get_candles` را تعریف می‌کند. برای فعال‌سازی داده‌ی زنده باید یک adapter واقعی و مجاز مطابق این قرارداد پیاده‌سازی و تست شود. مقدار `MARKET_DATA_PROVIDER` تا آن زمان باید `unconfigured` یا `demo` باقی بماند؛ نام‌های ناشناخته رد می‌شوند و هیچ adapter فرضی وجود ندارد.\n\n## محدودیت‌ها

تحلیل چندبازه‌ای صرفاً جهت روند سری‌های ارسالی را مقایسه می‌کند؛ هم‌ترازی زمانی کندل‌ها و تبدیل داده‌ی روزانه به هفتگی/ماهانه خودکار نیست. شکست‌ها نیز فقط بر اساس محدوده‌ی OHLC قبلی محاسبه می‌شوند و اثبات‌کننده‌ی شکست معتبر نیستند. ورودی قیمت‌ها و مقادیر OHLC باید متناهی و مثبت باشند (حجم متناهی و نامنفی است). ارزیابی کیفیت داده فقط تازگی و پوشش فراداده‌ی اعلام‌شده را بررسی می‌کند و صحت منبع یا قیمت‌ها را تأیید نمی‌کند. اسکنر چندنمادی نیز فقط سری‌های قیمت ارسالی را تحلیل می‌کند؛ فهرست کامل نمادهای بازار یا اتصال زنده هنوز فراهم نشده است. پیش از استفاده‌ی واقعی باید منبع داده‌ی مجاز و پایدار انتخاب شود و نتایج با داده‌ی تاریخی بک‌تست شوند.

### اسکن با Provider

- `POST /api/v1/market/scan-provider?market=all&max_symbols=50&limit=500&max_age_seconds=604800&lookback=60` برای دریافت کندل روزانه و تحلیل نمادهای موجود در universe تنظیم‌شده Provider.
- سقف هر درخواست ۱۰۰ نماد است؛ با `max_symbols` می‌توان تعداد را کمتر کرد. اگر universe بزرگ‌تر باشد، پاسخ `symbol_limit_reached: true` را اعلام می‌کند.
- خروجی `provider_reported` و `provider_verified: false` باقی می‌ماند. نمادهای بدون تاریخچه یا دارای خطای دریافت، جداگانه گزارش می‌شوند. این endpoint پوشش کامل بازار یا صحت مستقل داده را تضمین نمی‌کند.


- رتبه‌بندی اسکنر Provider به‌صورت اولویت‌دار انجام می‌شود: ابتدا `buy_watch`، سپس `hold` و بعد `sell_watch`؛ در هر گروه قدرت سیگنال مبنای مرتب‌سازی است و رتبه‌ی هر نماد در خروجی مشخص می‌شود. این رتبه‌بندی صرفاً غربال اولیه است، نه توصیه خرید یا فروش.

### برنامه ریسک مبتنی بر ATR

- اسکنر در صورت دریافت کندل‌های کامل OHLC، ATR(14) را از True Range محاسبه می‌کند.
- برای `buy_watch` یک سناریوی صعودی با حد ضرر ۱٫۵ برابر ATR و هدف ۲ برابر فاصله ریسک ارائه می‌شود؛ برای `sell_watch` سناریوی نزولی قرینه محاسبه می‌شود.
- نسبت پاداش به ریسک پیش‌فرض ۲ به ۱ است. در حالت `hold` برنامه ورود/خروج ساخته نمی‌شود.
- اگر OHLC کامل در دسترس نباشد، `risk_plan.status=unavailable` گزارش می‌شود؛ قیمت‌های close به‌تنهایی برای ساخت ATR جعل نمی‌شوند.
- این سطوح آموزشی‌اند و کارمزد، صف، شکاف قیمت، نقدشوندگی و لغزش را مدل نمی‌کنند.


### Historical backtesting (experimental)

- `POST /api/v1/backtest/run` accepts at least 60 OHLC candles with timezone-aware, strictly increasing timestamps.
- The first strategy is long-only: bullish EMA12/EMA26 crossover with RSI14 between 50 and 68. It does not short-sell.
- Signals are evaluated at candle close and entries execute at the next candle open. ATR-based stop and target levels are used; if both are touched in one candle, the stop is assumed first.
- Fees and slippage are configurable in basis points per side. Position size is bounded by risk-per-trade and maximum capital allocation.
- Results include individual trades, equity curve, net return, win rate, profit factor, and maximum drawdown.
- The endpoint only backtests candles supplied in the request. It does not yet fetch historical TSETMC data, model corporate actions, exchange price limits, queues, halts, or survivorship bias. Historical performance does not predict future results.


### مقایسه استراتژی‌های تاریخی

- `POST /api/v1/backtest/compare` سه استراتژی را روی دقیقاً همان کندل‌های ورودی اجرا می‌کند:
  1. EMA12/EMA26 همراه فیلتر RSI14؛ خروج با تقاطع نزولی EMA.
  2. تقاطع صعودی/نزولی MACD(12,26,9).
  3. بازگشت RSI14 از زیر ۳۰ به بالای ۳۰؛ خروج در RSI برابر یا بالاتر از ۶۵.
- هر سه روش long-only هستند و تنظیمات سرمایه، ریسک، ATR، کارمزد و لغزش مشترک دارند.
- رتبه‌بندی ابتدا بر اساس بازده خالص و در تساوی بر اساس افت سرمایه کمتر است؛ تعداد معاملات نیز نمایش داده می‌شود.
- این مقایسه برای غربال اولیه است، نه انتخاب خودکار استراتژی برنده. برای ارزیابی معتبرتر باید داده تعدیل‌شده، هزینه‌های واقعی، دوره خارج از نمونه و آزمون walk-forward اضافه شوند.



### آزمون حساسیت کارمزد و لغزش

- `POST /api/v1/backtest/sensitivity` یک استراتژی ثابت را روی همان تاریخچه، با چند سناریوی هزینه اجرا می‌کند؛ پیش‌فرض‌ها شامل پایه (۰٫۵ و ۵ واحد پایه)، متوسط (۱۰ و ۱۵) و سنگین (۲۵ و ۵۰) برای کارمزد و لغزش هر سمت هستند.
- سناریوها صرفاً فرض‌های نمونه و قابل تنظیم‌اند؛ این اعداد نرخ رسمی کارگزاری یا برآورد تأییدشده هزینه اجرای معاملات در ایران نیستند.
- خروجی برای هر سناریو بازده خالص، افت سرمایه، تعداد معاملات، نرخ برد و Profit Factor را گزارش می‌کند. همچنین تغییر سود خالص، بازده (واحد درصد) و افت سرمایه را نسبت به سناریوی `base` نشان می‌دهد؛ اگر سناریوی `base` تعریف نشده باشد، اولین سناریو مرجع مقایسه خواهد بود. شناسه سناریوها باید یکتا باشد.
- اثر نقدشوندگی/عمق سفارش هنوز مدل نشده است؛ چون داده معتبر عمق دفتر سفارش، حجم قابل‌اجرا و مدل اثر بازار در دسترس نیست، هیچ تعدیل نقدشوندگی ساختگی انجام نمی‌شود.
- تمام سناریوها از کندل‌های ارسالی کاربر استفاده می‌کنند و تأیید مستقل Provider ندارند. نتایج فرضی‌اند و تضمین‌کننده عملکرد آینده نیستند.



### Walk-forward backtesting (experimental)

- `POST /api/v1/backtest/walk-forward` selects one of the configured strategies using only each chronological training window, then evaluates that selected strategy on the immediately following, unseen test window.
- Defaults are 120 training candles, 90 out-of-sample candles, and a 90-candle step. Training and test windows must each contain at least 60 candles; the step cannot be shorter than the test window, preventing overlapping holdout windows.
- The strategy with the highest training net return is selected; lower training drawdown and then a higher trade count break ties. Folds with no training strategy trades are skipped.
- Each holdout window is simulated independently with the same starting capital, and its return is compounded into the aggregate equity curve. The first 60 candles inside each test window are available only for indicator warm-up; the strategy can still trade later candles in that test window.
- The result reports the strategy selected per fold, training and holdout metrics, aggregate out-of-sample return, trades, and drawdown. It uses only candles supplied in the request and never claims provider verification.
- This remains an experimental historical test, not a guarantee or a recommendation to trade. It does not remove data-quality, survivorship, corporate-action, liquidity, exchange-limit, or execution-model risks.


### تشخیص هشدارهای کیفیت کندل

- پاسخ `GET /api/v1/market/candles/{symbol}` فیلد `quality_flags` را نیز برمی‌گرداند.
- حجم صفر یا حجم ثبت‌نشده با کد `zero_volume` گزارش می‌شود؛ حجم ثبت‌نشده در پاسخ به‌صورت صفر نمایش داده می‌شود.
- تغییر قدرمطلق قیمت پایانی بیش از آستانهٔ پیش‌فرض ۲۰ درصد نسبت به کندل قبلی با کد `large_close_to_close_change` گزارش می‌شود.
- این آستانه صرفاً یک هشدار تشخیصی قابل تنظیم در تابع است، نه حد رسمی نوسان بازار. هیچ‌یک از این هشدارها به‌تنهایی کندل را رد نمی‌کند؛ تعدیل قیمت، توقف نماد، محدودیت نوسان و رویدادهای شرکتی باید جداگانه بررسی شوند.
- این هشدارها اصالت داده یا قابل‌معامله‌بودن قیمت را اثبات نمی‌کنند و وضعیت `provider_verified` همچنان `false` است.
