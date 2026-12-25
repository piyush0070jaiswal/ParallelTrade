# ParallelTrade 1.1

A private NSE research and paper-trading workspace with a C++20 engine, a React dashboard and SQLite accounts.

## Start here

Install Python 3.11+, CMake 3.20+ and a C++20 compiler with chrono formatting support, such as GCC 14. Extract the entire project. In the directory containing this README, run `python3 dashboard.py` (Windows `py dashboard.py`). Open [ParallelTrade](http://127.0.0.1:3000/). The UI is prebuilt. The personal archive includes the research snapshot. A source checkout downloads it on first launch.

- **Markets** shows NIFTY 50 stocks, daily and one-minute candles, sectors, watchlists and price alerts.
- **Backtest** compares six strategies against the index, includes costs and risk limits, checks serial versus parallel results and exports CSVs.
- **Paper trading** has separate historical and current-quote books. All orders are simulated.
- **Data** lists providers, dates and validation. The snapshot spans 1 December 2021 to 24 December 2026. One-minute coverage is limited to 24 December 2026.
- **Execution lab** opens the real minute session and retains earlier demonstrations.

Read the [market guide](docs/MARKETS.md) for exact sources, refresh commands, account storage, setup, assumptions, benchmark results and limitations. Use privately. No public redistribution or broker trading rights are implied.

## Real-data performance

[Breakout latency measurements](docs/LATENCY.md) include paired serial and parallel replays, first-use costs, the previous release and raw timings. The two-worker median speedups were 3.72× daily and 1.86× intraday on the test host.

## Execution lab examples

These older benchmarks use synthetic data. Open Execution lab before following the steps below.

- **Quick check.** Choose Run simulation → Use a sample → 500 symbols → Start simulation. With the default breakout strategy, expect 86 closed trades and ₹99,984 final value. This sample covers six minutes.
- **Original breakout, full day.** Choose Run simulation → Use a sample → Breakout benchmark → Start simulation. This selects 500 stocks, 375 minutes, two workers, one account and the original strategy. Open Performance to compare the two runs.
- **Optional statistical filter.** Choose Full day → Precompute → Breakout + robust filter (31 bars). Use four workers and clear Compare all six modes to run just Serial and Precompute. Clear Capture task trace to skip the extra diagnostic run. This built-in day has eight stocks, so expect more variation than the 500-stock benchmark.
- **Several accounts.** Choose Batch, enter a cash increment and run. The dashboard compares eight independent accounts with a sequential run. For arbitrary balances, use the batch CLI.
- **Review the benchmark.** Select a bundled demo and open Performance → Offline scaling. Switch between Breakout, Robust 31 and Batch. Saved measurements are separate from timings for your own data.

## Archived synthetic performance

Precompute now finalizes independent holds in parallel. It passes only possible account changes and conservative block boundaries to the coordinator, which preserves the original order of cash reservations, fills and exits. Large exports write and validate independent CSV files in parallel.

In 32 paired trials on 187,500 bars, two-worker Precompute took a median **18.12 ms** compared with **24.53 ms** for serial, a **1.35× speedup**. Serial was faster than two or four workers on the six-minute sample. All financial files matched the original serial engine. Results depend on hardware and workload.

[Original breakout benchmark](docs/BREAKOUT.md) · [CSV format](docs/PHASE6.md#csv-contract) · [CLI guide](docs/CLI.md) · [Raw timings](docs/evidence/phase8/trials.csv) · [Archived 0.7 benchmark](docs/PERFORMANCE.md)

The original minute simulator assumes exact next-open fills, zero fees and zero slippage. Benchmark results describe computing performance. They say nothing about investment returns. Phase 1–6 notes, samples and evidence document earlier releases.
