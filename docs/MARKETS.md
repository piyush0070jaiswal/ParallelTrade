# Real-market workspace · 1.4

Markets displays the latest available prices for NIFTY 50 stocks and the index. Watchlists, rankings, alerts and simulated live positions use fresh quotes when available. Historical charts, daily backtests and the minute replay use verified snapshots. The page shows the trading status and the date of the verified close separately.

## Market updates

- The server reads [Upstox exchange timings](https://api.upstox.com/v2/market/timings/2026-12-28) by date and [holiday descriptions](https://api.upstox.com/v2/market/holidays). It selects NSE cash, using Indian Standard Time. Regular hours are 09:15–15:30 IST. Timings take precedence over weekday assumptions, including weekend special sessions. Calendar entries refresh at least every ten minutes while online. The service stops offering live prices if it cannot confirm today's session from a calendar less than 30 minutes old.
- At close plus ten minutes, normally 15:40 IST, the updater checks for NSE's official report. It rechecks every ten minutes until all 50 closes reconcile. New data is staged separately. Only a verified snapshot replaces the active file. A missing report, incomplete candles, mismatched close or failed download leaves the prior snapshot available. The updater catches up after downtime. It runs while the host is awake. A sleeping personal preview cannot update until it wakes.
- The app refreshes open pages without a server restart. It checks for changes every 30 seconds outside market hours and every 2.5 seconds during a session. Dates remain those of the actual data. A short special session can advance daily history while the replay remains on the last complete regular day with 375 one-minute bars. Export the previous replay portfolio before resetting it.
- For broker prices the server requests [Upstox V3 feed authorization](https://upstox.com/developer/api-documentation/get-market-data-feed-authorize-v3/) and sends one binary subscription for 50 equities plus the index. It decodes the [V3 Protobuf feed](https://assets.upstox.com/feed/market-data-feed/v3/MarketDataFeed.proto) and publishes last trades to all dashboard sessions. Tokens stay on the server. Configure UPSTOX_ACCESS_TOKEN_FILE in the local server or updater environment. A local process may also use UPSTOX_ACCESS_TOKEN. Replace expired tokens through the provider's approved process. The worker rereads the file and reconnects. Automatic token renewal is outside this integration.
- If no usable stream is available, the worker requests [completed intraday bars](https://upstox.com/developer/api-documentation/v3/get-intra-day-candle-data/) in rotation, roughly once per minute per instrument. Provider availability and network latency can extend that interval. The UI labels these prices as delayed. Individual stocks without a current price show their last verified close. Only fresh quotes enter intraday rankings. Daily high, low, volume and historical candles remain from the verified session.
- The server rejects future observations, stale snapshots of the price feed, ticks older than 30 seconds and completed minute bars older than 150 seconds. It checks the quoted price again on paper orders. A missing price disables that instrument's live order and hides total equity for portfolios lacking a fresh mark. No real orders are sent.
- Run only one writer per data directory. Set PT_AUTO_UPDATE=0 for offline local research. The production updater is a separate process. The read-only web replicas share its snapshot, calendar and prices. Do not store tokens alongside those files.

## Data and reproducibility

The original reference snapshot collected on 25 December 2026 IST contains 62,473 daily stock candles, 1,258 NIFTY 50 price-index candles and 18,750 one-minute stock candles. It covers 1 December 2021 through 24 December 2026 for daily data. The one-minute dataset is the regular session on 24 December 2026 only. JIOFIN has 831 daily observations beginning 21 August 2023. The engine leaves pre-listing periods empty.

- [NSE Indices](https://www.niftyindices.com/IndexConstituent/ind_nifty50list.csv) supplied the constituent list, issuer names, industries and ISINs. Using one list for all years introduces survivorship bias. The results cannot establish how historical index constituents performed.
- [Upstox Historical Candle API v3](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/) supplied OHLCV and NIFTY 50 price-index levels. The collector converts prices to paise, validates timestamps, positive OHLC ranges, volume, duplicates and complete session coverage. Bars use IST and the provider's adjustment conventions. Corporate actions can affect returns. Daily closing prices need not equal the last minute’s close.
- [NSE cash market report for 24 December](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_24122026.csv) independently matched 50 of 50 daily stock closes. Earlier prices and individual minute bars have not all been independently checked.

The [source manifest](evidence/market/sources.json) records request URLs, retrieval times and SHA-256 checksums for the 103 source responses. The personal ZIP contains the normalized snapshot. Git excludes the price cache, account database and raw downloads. A checkout with no snapshot runs the collector on first start. An internet connection and provider access are required for collection and live quotes. Provider revisions or membership changes may alter later downloads. Check market-data display and redistribution rights before sharing prices or operating a commercial service.

Automatic refresh is enabled by default. To rebuild manually with the regular updater stopped, use `python3 -m market.collect --refresh`. For reproducible experiments, supply explicit --start, --end and --session dates and a separate PT_DATA directory so the production snapshot is left intact.

The collector rejects incomplete minutes, in-range gaps and mismatched latest closes. A failed refresh leaves the previous snapshot in place. Export or close existing paper positions before changing the universe or history. Saved setups rerun against the current snapshot.

## Backtests

Select the universe, date window, strategy, cash, workers, costs and risk limits. Compare all strategies evaluates the six strategies under the same configuration. Select a comparison row to view trades, equity and timings. Save setup stores inputs. Export trades or equity to preserve the result.

The daily C++ engine applies the original three-close breakout signal to daily bars. It also accepts the Robust 31 filter, 10/30 SMA crossover, simple RSI(14) below 30, MACD(12,26,9) bullish crossover and a 20-session lower Bollinger band break. Warm-up begins at the selected start. Entries require positive volume. Signals use completed bars only. Fills use the following opening price with adverse slippage and separate fees. Positions exit at the open after the selected holding period. The engine skips entries too late to exit within the window. It sells first, then buys in symbol order without borrowing. It sizes whole shares by the configured fraction of initial cash. A close-to-peak drawdown at the threshold blocks all new entries for the rest of the run. Open positions exit on schedule, so losses can exceed that threshold.

Daily research uses configurable costs and sizing. The original minute engine in Execution lab retains its original ten-share order size, ₹20,000 cap, reservation rules and zero modeled costs. Run simulation → Use a sample → NSE · real session replays the downloaded day. Built-in synthetic demonstrations remain labelled separately.

CAGR uses calendar days when at least one year is covered. Maximum drawdown uses marked daily equity. Sharpe uses sample standard deviation of daily returns, 252 annual sessions and a zero risk-free rate. Profit factor divides gross positive net trades by absolute losing trades. An undefined ratio displays a dash. The benchmark rebases the NIFTY 50 price index to starting cash. There is no separate dividend, tax, order-book or partial-fill model.

### Measured results

See the [1.1 latency comparison](LATENCY.md) for the current Breakout engine. The six-strategy measurements below are from 1.0.

[Detailed results](evidence/market/daily.csv) and [21 paired trials per rule](evidence/market/trials.csv) used a Linux Release build with GCC 14.2 and four CPU cores available. Two workers and serial produced the same daily equity, trade records, skipped counts and risk-halt dates in all 126 pairs. Work includes signal evaluation, worker setup and portfolio accounting. File loading, parsing and rendering are excluded. Run order alternates. Timings vary with hardware and system load.

The default daily breakout run started at ₹1,00,000 with 10% per entry, eight positions maximum, one session held, 10 bps of fees and 5 bps of slippage each way. It halted new entries on 13 June 2022 after hitting the 20% drawdown trigger. Final cash was ₹78,389.66, a 21.61% loss over 848 trades. All six default strategies lost money in this test. A timing improvement conveys no investment advantage.

## Paper trading and accounts

Replay and Live each start with ₹1,00,000 of simulated cash. Replay fills at a known historical minute close and advances manually. It is a practice tool with access to historical prices. Live mode uses the shared Upstox source and freshness rules above. Never enter brokerage credentials into the account form.

Paper fills use the displayed price without costs and are capped at ₹25,000 per stock at purchase. Selling more than held and stale live quotes are refused. Live equity is hidden when any position lacks a current mark. In-page alerts use the displayed price. There is no background notification service. Export before resetting a book.

Sign in before saving work to keep it across devices with access to this server. Guest and registered workspaces are separate. Sessions expire after seven days. Passwords use salted scrypt hashes. Session IDs are stored hashed. The private SQLite file contains usernames, watchlists, alerts, paper books and saved setups. Use the [backup instructions](OPERATIONS.md). Email recovery is available in production mode. Use a unique password.

## Owner access and member accounts

Use `python3 -m market.owner` on the server with the same working directory and `PT_DATA` setting as the dashboard. The link targets loopback on port 3000. If you use a private HTTPS origin, replace only the address before the fragment. Anyone with the invitation and access to the site can claim the owner role until the invitation is used or expires. Only an invitation digest is stored. The command refuses to replace an active owner.

**Admin** shows registered usernames, session counts, access status, last sign-ins and recent events. The event log retains the latest 500 changes and displays 30. Suspension ends existing sessions and blocks sign-in until restored. It preserves account data. Pausing registration leaves guest access and existing sign-ins available. Public research views and the execution lab are still available to visitors with access to the server. Server-side checks protect account data and administration.

**Account** allows a signed-in member to end other sessions. Changing the password requires the current password and replaces every session, including the current session, which receives a fresh cookie. There is no email reset. Guest data expires with its session and does not transfer on sign-up. Browser theme and candle preferences are local to the device.

The welcome chart uses the most recent 21, 63, 126 or 252 index closes. The percentage is for the selected period. Watchlist sparklines use 24 closes and the adjacent percentage compares the current price to the prior close. SMA 20 averages the current and preceding 19 closes at the selected interval. It is a visual overlay and has no effect on the strategy.

## Private hosting and checks

Run the Python service on loopback or behind a private authenticated HTTPS gateway like the owner-only Cloud preview. Keep a persistent, writable `PT_DATA` directory for the snapshot, cache and SQLite database. Set the working directory to the repository root. Preserve the public host header and cookies. Restrict access to the application port. Do not expose the built-in server directly to the public internet. This release has no exchange order route. For the separate production stack follow the [operations guide](OPERATIONS.md). Public launch still requires verified infrastructure, a security review, licensed data and review of applicable broker and regulatory requirements.

For development, use Python 3.11+, CMake 3.20+, a C++20 compiler with chrono formatting and Node 20+ for UI changes. Browser checks use Playwright for Python and Chromium on PATH.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel 4
ctest --test-dir build --output-on-failure
(cd viewer && npm ci && npm run build)
python3 tests/check_viewer.py
python3 tests/check_dashboard.py --full
python3 tests/check_access.py
python3 tests/check_market.py
python3 tests/check_feed.py
python3 -m tools.market_benchmark
```
