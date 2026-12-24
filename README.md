# ParallelTrade 0.9

ParallelTrade is a C++20 paper-trading simulator with six replay modes and a separate batch runner. It verifies financial results against serial execution before comparing replay speed. A Python adapter serves the bundled React dashboard. No broker connection or Node installation is needed to run it.

The 0.9 dashboard uses the 0.8 engine and trading rules. Open `viewer/index.html` offline to explore the bundled examples. Trading results shows portfolio and profit trends, closed trades per interval and cumulative win rate. Use **30m**, **60m** or **Day** to view the latest minutes of a full session. Expand the chart for detail. Focus the chart and use the arrow keys, Home or End to inspect a minute. Select Buy, Sell or Hold in the legend to filter decisions.

## Start here

Install Python 3.10+, CMake 3.20+ and a C++20 compiler with chrono formatting support. Extract the entire project, open a terminal in the directory containing this README and run `python3 dashboard.py` (Windows `py dashboard.py`). Open [the local dashboard](http://127.0.0.1:3000/).

- **Quick check.** Choose Run simulation → Use a sample → 500 symbols → Start simulation. With the default breakout strategy, expect 86 closed trades and ₹99,984 final value. This sample covers six minutes.
- **Original breakout, full day.** Choose Run simulation → Use a sample → Breakout benchmark → Start simulation. This selects 500 stocks, 375 minutes, two workers, one account and the original strategy. Open Performance to compare the two runs.
- **Optional statistical filter.** Choose Full day → Precompute → Breakout + robust filter (31 bars). Use four workers and clear Compare all six modes to run just Serial and Precompute. Clear Capture task trace to skip the extra diagnostic run. This built-in day has eight stocks, so expect more variation than the 500-stock benchmark.
- **Several accounts.** Choose Batch, enter a cash increment and run. The dashboard compares eight independent accounts with a sequential run. For arbitrary balances, use the batch CLI.
- **Review the benchmark.** Select a bundled demo and open Performance → Offline scaling. Switch between Breakout, Robust 31 and Batch. Saved measurements are separate from timings for your own data.

## What changed

Precompute now finalizes independent holds in parallel. It passes only possible account changes and conservative block boundaries to the coordinator, which preserves the original order of cash reservations, fills and exits. Large exports write and validate independent CSV files in parallel.

In 32 paired trials on 187,500 bars, two-worker Precompute took a median **18.12 ms** compared with **24.53 ms** for serial, a **1.35× speedup**. Serial was faster than two or four workers on the six-minute sample. All financial files matched the original serial engine. Results depend on hardware and workload.

[Original breakout benchmark](docs/BREAKOUT.md) · [CSV format](docs/PHASE6.md#csv-contract) · [CLI guide](docs/CLI.md) · [Raw timings](docs/evidence/phase8/trials.csv) · [Archived 0.7 benchmark](docs/PERFORMANCE.md)

The simulator assumes exact next-open fills, zero fees and zero slippage. Benchmark results describe computing performance. They say nothing about investment returns. Phase 1–6 notes, samples and evidence document earlier releases.
