# ParallelTrade

ParallelTrade is a C++20 paper-trading simulator. It replays the same trading day in [five execution modes](docs/CLI.md#compare-parallel-runs-with-serial) to see when parallel processing saves time.

## How it works

1. Upload a CSV of one-minute stock prices and volume, or choose a built-in sample.
2. The engine looks for stocks whose price closes above the minute’s open and the previous three closes, with at least 500 shares traded that minute.
3. The React dashboard compares execution time, shows profit and loss, and lets you trace each decision back to its worker.

Each parallel mode must match the serial run’s trades and balances before the dashboard reports its speedup.

## Quick start

Install Python 3.10+, CMake 3.20+, and a C++20 compiler with chrono formatting support. From the repository root, run `python3 dashboard.py` or `py dashboard.py` on Windows.

Open [the local dashboard](http://127.0.0.1:3000/) and select **Run simulation → Use a sample → 500 symbols → Start simulation**. With the default settings, expect **86 closed trades** and a final balance of **₹99,984**.

[CSV format](docs/PHASE6.md#csv-contract) · [Command-line guide](docs/CLI.md) · [Benchmark results](docs/PHASE6.md#final-measurements)
