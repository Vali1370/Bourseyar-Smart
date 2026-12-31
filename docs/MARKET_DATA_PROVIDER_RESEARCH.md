# Market data provider research

## Decision (2026-12-30)

**Candidate for a controlled integration spike:** `ghodsizadeh/tehran-stocks` v3, used as a dependency rather than copying its transport/parsing implementation.

Repository: https://github.com/ghodsizadeh/tehran-stocks  
Documentation: https://ghodsizadeh.github.io/tehran-stocks/

The upstream repository advertises:
- TSETMC-backed quote and daily OHLCV history retrieval.
- Adjusted and unadjusted history.
- Instrument search, market overview, order book, and individual/institutional flow.
- Persian symbol normalization and Jalali date conversion.
- Python 3.11+ requirement and an MIT license for the SDK code.

The current upstream README documents the sync client surface as `Client()`, `client.prices.quote(symbol)`, `client.prices.history(symbol, days=..., adjusted=...)`, and `client.instruments.search(query)`.

## Important limitations and release gates

1. **The SDK's MIT license covers the SDK code, not automatically the underlying TSETMC data.** It is not evidence that Bourseyar may redistribute, cache indefinitely, or commercially resell market data. Obtain/verify the applicable data-use terms before public production use.
2. The upstream source describes the TSETMC JSON interface as an upstream dependency. Endpoint behavior and availability can change; it is not a contractual uptime guarantee.
3. The inspected public SDK surface supports searching instruments by a supplied query. This research did not establish a documented, complete all-market instrument-directory method suitable for the scanner's full-universe requirement. Do not emulate a full directory by guessing prefixes or scraping HTML.
4. TSETMC requests may be inaccessible from some hosting regions. The separate Rust client documentation also reports an in-Iran hosting constraint; this is a deployment risk to test, not a universal guarantee about every client or endpoint.
5. No live request has been made by Bourseyar in this research step. No provider is considered connected or verified.

## Proposed integration sequence

1. Confirm data-use/redistribution terms and the intended deployment region.
2. Run a small, opt-in live connectivity probe from the actual deployment environment.
3. Verify exact-symbol lookup and daily history against a manually checked source sample; record source retrieval time, exchange session date, timezone assumptions, and whether prices are adjusted.
4. Establish complete and correctly classified TSE/IFB instrument-universe coverage before enabling all-market scans.
5. Add a provider adapter behind the existing `MarketDataProvider` contract only after the above gates pass.
6. Keep live integration tests opt-in; keep deterministic fixture tests as the default CI suite.
7. Until all gates pass, the API must continue to report data as unavailable/demo and must not generate production-labelled signals from unverified input.

## Alternatives reviewed

- `mahs4d/tsetmc-api`: MIT-licensed, but the inspected PyPI release is older (2023); less attractive than the current v3 SDK for a new integration.
- `s-diaco/tse-data`: another TSETMC client; further API and maintenance review would be required.
- Direct use of undocumented endpoints: rejected as the first implementation path because it increases schema-drift and operational risk.

## Sources

- Tehran Stocks SDK: https://github.com/ghodsizadeh/tehran-stocks
- TSETMC endpoint notes (third-party, explicitly undocumented): https://github.com/mazaheriMahdi/fis-agent/blob/main/docs/domain/tsetmc-api.md
- Older tsetmc-api package: https://pypi.org/project/tsetmc-api/
- tse-data client: https://github.com/s-diaco/tse-data

## Implementation update (2026-12-31)

A first opt-in adapter now exists at `backend/app/providers/tehran_stocks.py` and is registered as `MARKET_DATA_PROVIDER=tehran-stocks`. It uses the upstream v3 sync client for exact ticker search and adjusted daily OHLCV history. The dependency is constrained to `tehran-stocks>=3,<4`.

The adapter deliberately requires `MARKET_SYMBOLS` (comma-separated exact tickers). It does **not** claim to enumerate every TSE/IFB instrument. `provider-status` remains `unavailable` when the adapter is selected but no explicit ticker universe is configured. Only daily candles are currently supported. No live TSETMC request has yet been verified from Bourseyar's runtime, and the adapter must not be treated as production-verified until connectivity, field correctness, data freshness, and terms of use are checked.

Example configuration for a limited manual probe (not full-market coverage):

```dotenv
MARKET_DATA_PROVIDER=tehran-stocks
MARKET_SYMBOLS=فولاد,فملی,کگل
```


## API exposure update (2026-12-31)

The opt-in adapter is now exposed through two read-only API routes:

- `GET /api/v1/market/symbols?market=all|tse|farabourse`
- `GET /api/v1/market/candles/{symbol}?timeframe=1d&limit=500`

Both routes identify the adapter and return `data_status=provider_reported` with `provider_verified=false`. The symbols route explicitly reports `configured_universe_only`; the API does not imply full-market coverage. Requests fail closed with HTTP 503 when no provider is configured, reject unsupported parameters, and return a gateway error if the upstream request fails.

Deterministic API tests use fake providers. They do not prove live TSETMC connectivity, correctness of upstream data, legal permission to redistribute data, or complete instrument coverage. The existing release gates above remain in force.

## Provider-backed scan update (2026-12-31)

A bounded scan route is now available:

`POST /api/v1/market/scan-provider`

It reads the configured symbol universe from the selected provider, requests daily candles for at most 100 symbols per call (default 50), and reuses the existing stale-data and minimum-history checks before ranking candidates. Per-symbol upstream failures are reported separately instead of being silently treated as valid data. The response remains `data_status=provider_reported`, `provider_verified=false`, and `coverage=configured_universe_only`; it reports when the configured list was truncated by the request cap. This is not a full-market scanner and is not a live-connectivity verification. Default CI uses deterministic fake providers only.


## Scanner ranking update (2026-12-31)

The provider-backed scan now orders candidates by action group: `buy_watch` first, `hold` second, and `sell_watch` third. Within bullish and bearish groups, stronger directional scores are prioritized; neutral candidates are ordered by absolute score. A 1-based rank is included for each candidate. This is a screening order only, not a trade recommendation or a claim of predictive performance. Deterministic tests cover bullish-versus-bearish ordering.

## ATR risk-plan update (2026-12-31)

The scan pipeline now passes validated OHLC candles into an ATR(14) risk-plan helper. It uses true range (including gaps versus the previous close), a default 1.5 ATR stop distance, and a 2:1 illustrative reward-to-risk target. Bullish and bearish watch actions receive directionally mirrored scenarios; neutral actions receive no entry/exit plan. If OHLC is absent or invalid, the plan is marked unavailable rather than inferred from close-only data. These are educational levels and do not model fees, queues, gaps, liquidity, or slippage. Deterministic unit and scanner-integration tests cover the calculation and fail-closed behavior.
