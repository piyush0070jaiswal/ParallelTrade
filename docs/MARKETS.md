# Real-market workspace · 1.3

ParallelTrade is a private NSE research and paper-trading application. Open Markets to filter the constituent table by industry, volume or daily return. Pick a stock, choose 1D for the captured minute session or a longer daily range, and switch the chart between candles and lines. Star stocks for the watchlist. Prices in Markets are a closing snapshot. The Live tab in Paper trading requests fresh quotes separately.

## Data and reproducibility

The snapshot collected on 25 December 2026 IST contains 62,473 daily stock candles, 1,258 NIFTY 50 price-index candles and 18,750 one-minute stock candles. It covers 1 December 2021 through 24 December 2026 for daily data. The one-minute dataset is the regular session on 24 December 2026 only. JIOFIN has 831 daily observations beginning 21 August 2023. The engine leaves pre-listing periods empty.

- [NSE Indices](https://www.niftyindices.com/IndexConstituent/ind_nifty50list.csv) supplied the constituent list, issuer names, industries and ISINs. Using one list for all years introduces survivorship bias. The results cannot establish how historical index constituents performed.
- [Upstox Historical Candle API v3](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/) supplied OHLCV and NIFTY 50 price-index levels. The collector converts prices to paise, validates timestamps, positive OHLC ranges, volume, duplicates and complete session coverage. Bars use IST and the provider's adjustment conventions. Corporate actions can affect returns. Daily closing prices need not equal the last minute’s close.
- [NSE cash market report for 24 December](https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_24122026.csv) independently matched 50 of 50 daily stock closes. Earlier prices and individual minute bars have not all been independently checked.

The [source manifest](evidence/market/sources.json) records request URLs, retrieval times and SHA-256 checksums for the 103 source responses. The personal ZIP contains the normalized snapshot. Git excludes the price cache, account database and raw downloads. A checkout with no snapshot runs the collector on first start. An internet connection and provider access are required for collection and live quotes. Provider revisions or membership changes may alter later downloads. Check market-data display and redistribution rights before sharing prices or operating a commercial service.

To refresh, stop the server, back up the private data directory and choose a completed regular trading day with an available NSE report. Run the following from the project root, changing dates as needed.

```sh
python3 -m market.collect --start 2021-12-01 --end 2026-12-24 --session 2026-12-24 --refresh
python3 dashboard.py
```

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

Replay and Live each start with ₹1,00,000 of simulated cash. Replay fills at a known historical minute close and advances manually. It is a practice tool with access to historical prices. Live mode polls the selected instrument every 30 seconds while open. It uses [Upstox intraday candles](https://upstox.com/developer/api-documentation/v3/get-intra-day-candle-data/) or, if the server has `UPSTOX_ACCESS_TOKEN`, [Upstox full quotes](https://upstox.com/developer/api-documentation/get-full-market-quote/). Keep that token only in the server environment. The application only reads quotes. Never enter brokerage credentials into the account form. The closing-day test returned no current quote. Fresh market-hours fills and authenticated broker access still need verification.

Paper fills use the displayed price without costs and are capped at ₹25,000 per stock at purchase. Selling more than held and stale live quotes are refused. Live equity is hidden when any position lacks a current mark. Alerts check the snapshot and the selected instrument in the paper view. There is no background notification service. Export before resetting a book.

Sign in before saving work to keep it across devices with access to this server. Guest and registered workspaces are separate. Sessions expire after seven days. Passwords use salted scrypt hashes. Session IDs are stored hashed. The private SQLite file contains usernames, watchlists, alerts, paper books and saved setups. Use the [backup instructions](OPERATIONS.md). Email recovery is available in production mode. Use a unique password.

## Owner access and member accounts

Use `python3 -m market.owner` on the server with the same working directory and `PT_DATA` setting as the dashboard. The link targets loopback on port 3000. If you use a private HTTPS origin, replace only the address before the fragment. Anyone with the invitation and access to the site can claim the owner role until the invitation is used or expires. Only an invitation digest is stored. The command refuses to replace an active owner.

**Admin** shows registered usernames, session counts, access status, last sign-ins and recent events. The event log retains the latest 500 changes and displays 30. Suspension ends existing sessions and blocks sign-in until restored. It preserves account data. Pausing registration leaves guest access and existing sign-ins available. Public research views and the execution lab are still available to visitors with access to the server. Server-side checks protect account data and administration.

**Account** allows a signed-in member to end other sessions. Changing the password requires the current password and replaces every session, including the current session, which receives a fresh cookie. There is no email reset. Guest data expires with its session and does not transfer on sign-up. Browser theme and candle preferences are local to the device.

The welcome chart uses the most recent 21, 63, 126 or 252 index closes. The percentage is for the selected period. Watchlist sparklines use 24 closes and the adjacent percentage compares the last two. SMA 20 averages the current and preceding 19 closes at the selected interval. It is a visual overlay and has no effect on the strategy.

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
python3 -m tools.market_benchmark
```
