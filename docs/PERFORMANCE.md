# ParallelTrade 0.7 performance report

This archived report covers version 0.7. See [the 0.8 breakout results](BREAKOUT.md) for the current engine. For a full day with the additional Robust 31 calculation, try Precompute. For a grid of starting balances on the same data, use Batch.

## Results on the same input

Each single replay processes 187,500 one-minute bars. The batch processes eight portfolios on that same data, for 1,500,000 decisions per trial. Speedup divides the matching sequential median by the candidate median. A win means the candidate finished faster than the matching reference in the same round.

| Workload | Mode | Workers | Median ms | Speedup | Wins out of 9 |
|---|---|---:|---:|---:|---:|
| One breakout | Serial | 1 | 45.735 | 1.00× | — |
| One breakout | Precompute | 2 | 46.527 | 0.98× | 4 |
| One breakout | Precompute | 4 | 47.528 | 0.96× | 3 |
| One Robust 31 | Serial | 1 | 195.715 | 1.00× | — |
| One Robust 31 | Precompute | 2 | 92.229 | 2.12× | 9 |
| One Robust 31 | Precompute | 4 | 71.468 | 2.74× | 8 |
| Eight breakout accounts | Batch | 1 | 261.287 | 1.00× | — |
| Eight breakout accounts | Batch | 2 | 137.001 | 1.91× | 8 |
| Eight breakout accounts | Batch | 4 | 101.132 | 2.58× | 8 |

[All 15 configurations and quartiles](evidence/phase7/summary.csv) · [135 measured trials](evidence/phase7/trials.csv) · [Build, hardware, seed and input checksum](evidence/phase7/environment.json)

One-worker Precompute recorded 41.348 ms on the original rule. This result uses no parallelism. The middle 50% of its timings overlap serial. On the robust strategy, four-worker Precompute ranged from 61.546 to 90.505 ms between the first and third quartile. Two workers won every robust trial, while four had the best median. Timings vary on a shared machine. No universal speedup is assumed.

## Why performance changes

- The default rule compares the close to the open and three completed closes, then checks volume. Thread coordination, memory traffic, ledger updates and latency measurements are significant next to this little arithmetic.
- Robust 31 keeps the default entry conditions and adds a rolling median and median absolute deviation over the 31 previous closes. A worker computes the filter for every bar so the inspector can display it. No synthetic CPU delay is used. The strategy changes which entries qualify. Each comparison uses the same strategy on both sides.
- Precompute splits minutes into contiguous blocks. Each worker initializes its three-close history from earlier data, then visits the symbols in order within each minute. The robust calculation reads the prior 31 closes directly from the validated read-only session. Only the current and earlier bars may affect a signal. The coordinator joins once, replays the account chronologically and resolves orders in symbol order. The extra matrix costs one Checks record per bar. This mode cannot consume a paced live stream.
- Batch assigns contiguous ranges of portfolios to a bounded number of workers. Each account uses the serial engine. The caller handles one range. There is no nested worker pool. With eight accounts, a speedup applies to their combined completion time.
- Partition and adaptive batches now write contiguous symbol ranges. The bounded scheduler still handles the online modes. The new offline paths avoid scheduler locks. Partition and Adaptive remain workload sensitive. See the full table for those results.

## Measurement protocol

Linux x86-64, AMD EPYC 7763, four-core CPU quota, GCC 14.2, C++20 Release with -O3 and NDEBUG. Portable flags, no native CPU option, link-time optimization, tracing, pacing or stress load. Input is synthetic OHLCV with seed 1601, 500 symbols and 375 minutes. Single-account cash is ₹100,000. The eight portfolios start at ₹10,000 through ₹80,000 in ₹10,000 increments.

The C++ harness warms each configuration once, rotates execution order and measures nine repetitions with a monotonic clock. Timing surrounds the entire simulate or simulate_batch function call. It includes allocation, scheduler setup, thread launch, calibration where applicable, signal work, joining, account updates and result construction. The session is parsed once before the trials. CSV writing, checking reference results and destruction of the returned results are outside the timer. Standard dashboard metrics for a single run use a narrower internal clock and are not interchangeable with these measurements.

The harness compares all decisions, ledger events and portfolio snapshots to independent serial calls. Trades are derived from the ledger. A mismatch aborts the campaign before the summary is produced. A separate integration test compares all four business CSV files, including trades, across six modes. The interactive Batch dialog checks account summaries only and displays one timing per setting.

## Reproduce from the repository root

Use a fresh output directory. Close other workloads for the timing run.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel 4
ctest --test-dir build --output-on-failure
python3 tests/check_random.py
python3 tests/check_strategy.py
python3 tools/compare_speed.py --output runs/speed --repeats 9
```

The script uses a single-configuration CMake Release build. For multi-configuration builds, use a single-config generator such as Ninja for this script. To benchmark a custom CSV with the compiled harness directly, use `./build/speed viewer/samples/day.csv 9`. The built-in benchmark covers Precompute, Adaptive, Partition and Batch. For separate file-export benchmarks, including Pool and DAG, use `tools/benchmark.py` as documented in [the CLI guide](CLI.md).

To try machine-specific tuning, create a separate build with `-DPT_NATIVE=ON -DPT_IPO=ON` and repeat the full comparison with `--build build-optimized`. Native tuning applies to GCC and Clang. Avoid distributing a native binary to a different CPU. The optional flags are off by default.

The bundled viewer runs without Node. To rebuild it after editing TypeScript, run `npm ci` and `npm run build` inside viewer. Browser checks use Python Playwright and Chromium. Run `python3 tests/check_viewer.py` and `python3 tests/check_dashboard.py` from the repository root.
